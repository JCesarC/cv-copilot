"""Choose the facts of a CV and their order (docs/spec.md, section 6).

Plain rules instead of a model: the same coverage always gives the same CV, and every choice can be
explained. What needs judgment, whether a fact supports a requirement, is already in the coverage.
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence, Set
from dataclasses import dataclass
from datetime import date
from uuid import UUID, uuid5

from copilot.domain import (
    PRACTICE_KINDS,
    SKILL_SEPARATOR,
    WORK_KINDS,
    Angle,
    CoverageStatus,
    DraftLine,
    Fact,
    FactKind,
    FactVariant,
    Language,
    PostingRequirement,
    RequirementCoverage,
    RequirementKind,
    Role,
    RoleText,
    Section,
    Technology,
)
from copilot.validation.names import find_names, technology_names

MAX_LINES_PER_JOB = 5
MIN_LINES_PER_JOB = 3
"""A job with little to do with the posting keeps some lines: without them it would be a hole in the
history of the candidate."""
MAX_PROJECTS = 2
MAX_LINES_PER_PROJECT = 3
"""Unlike a job, a project that is missing leaves no hole, so only the most relevant ones appear."""
MAX_CREDENTIALS = 6
MAX_SKILLS = 25
MAX_SKILLS_WITH_ROOM = 40
"""The technologies that the posting names always appear, even if they are more."""
HIGHLIGHT_POINTS = 4
"""What the mark of the maintainer adds, as much as a must-have that is covered."""

_POINTS = {
    (RequirementKind.MUST, CoverageStatus.COVERED): 4,
    (RequirementKind.MUST, CoverageStatus.PARTIAL): 2,
    (RequirementKind.NICE, CoverageStatus.COVERED): 2,
    (RequirementKind.NICE, CoverageStatus.PARTIAL): 1,
}

_ANGLES = {
    Role.SOFTWARE: (Angle.ANY, Angle.BACKEND, Angle.FULL_STACK, Angle.CLOUD, Angle.AI),
    Role.BACKEND: (Angle.BACKEND, Angle.ANY, Angle.FULL_STACK, Angle.CLOUD, Angle.AI),
    Role.CLOUD: (Angle.CLOUD, Angle.ANY, Angle.BACKEND, Angle.FULL_STACK, Angle.AI),
    Role.AI: (Angle.AI, Angle.ANY, Angle.BACKEND, Angle.FULL_STACK, Angle.CLOUD),
    Role.FULL_STACK: (Angle.FULL_STACK, Angle.ANY, Angle.BACKEND, Angle.CLOUD, Angle.AI),
}
"""Which phrasing of a fact each role prefers."""

_SECTIONS = {
    FactKind.ACHIEVEMENT: Section.EXPERIENCE,
    FactKind.RESPONSIBILITY: Section.EXPERIENCE,
    FactKind.PROJECT: Section.PROJECTS,
    FactKind.EDUCATION: Section.EDUCATION,
    FactKind.CERTIFICATION: Section.CREDENTIALS,
    FactKind.COURSE: Section.CREDENTIALS,
    FactKind.SPOKEN_LANGUAGE: Section.LANGUAGES,
}


@dataclass(frozen=True)
class PlannedLine:
    """A line of the CV before it is drafted."""

    section: Section
    source: str
    """The approved text. A draft can only shorten or reorder it. A headline or summary is fixed."""
    fact_ids: tuple[UUID, ...]
    variant_ids: tuple[UUID, ...] = ()

    def with_text(self, text: str) -> DraftLine:
        return DraftLine(
            section=self.section, text=text, fact_ids=self.fact_ids, variant_ids=self.variant_ids
        )


type PageCounter = Callable[[Sequence[DraftLine]], int]
"""How many pages a CV with these lines takes."""


@dataclass(frozen=True)
class Skill:
    name: str
    fact_id: UUID
    requested: bool
    """Whether the posting names it."""


@dataclass(frozen=True)
class Selection:
    lines: tuple[PlannedLine, ...]
    """In the order to print them. The skills are the longest list that can appear."""
    skills: tuple[Skill, ...]
    """The ones of that list, the first ones to print first."""
    without_variant: tuple[Fact, ...]
    """Facts that cannot be used until the maintainer approves a variant in this language."""
    left_out: tuple[Fact, ...]
    """Facts that could be in the CV and are not, because of a limit. Work that has nothing to do
    with the posting is not listed."""


@dataclass(frozen=True)
class _Proof:
    """That a fact supports something that the CV has to show."""

    claim_id: UUID
    """A requirement, a fact that the summary cites or the highlight of a fact."""
    points: int
    must: bool
    names_technologies: bool
    """Whether the requirement names any."""
    technologies: frozenset[str]
    """The ones that the line of the fact names too."""


type _Shown = tuple[UUID, str | None]
"""A requirement or a fact of the summary, or one of the technologies that a requirement names."""


def select_lines(
    *,
    facts: Iterable[Fact],
    variants: Iterable[FactVariant],
    requirements: Sequence[PostingRequirement],
    coverage: Sequence[RequirementCoverage],
    language: Language,
    role: Role,
    headline: RoleText | None = None,
    summary: RoleText | None = None,
) -> Selection:
    verified = [fact for fact in facts if fact.verified_at is not None]
    angles = _ANGLES[role]
    chosen = _phrasings(verified, variants, requirements, language, angles)
    support = _support(verified, chosen, requirements, coverage, summary)
    points = {fact.id: _value(fact, support, Counter()) for fact in verified}

    def rank(fact: Fact) -> tuple[object, ...]:
        """What the posting asks for goes first, then what suits the role, then the latest."""
        variant = chosen.get(fact.id)
        return (
            -points[fact.id],
            angles.index(variant.angle) if variant else len(angles),
            fact.kind is FactKind.RESPONSIBILITY,
            -(fact.end_date or date.max).toordinal(),
            fact.title or "",
            fact.id,
        )

    ranked = sorted(verified, key=rank)
    usable = [fact for fact in ranked if fact.id in chosen]
    by_section: defaultdict[Section, list[Fact]] = defaultdict(list)
    for fact in usable:
        by_section[_SECTIONS[fact.kind]].append(fact)
    jobs = _by_heading(by_section[Section.EXPERIENCE])
    projects = _by_heading(by_section[Section.PROJECTS])
    by_section[Section.EXPERIENCE] = [fact for job in jobs for fact in job]
    by_section[Section.PROJECTS] = [fact for project in projects for fact in project]
    by_section[Section.EDUCATION].sort(key=lambda fact: fact.end_date or date.max, reverse=True)

    # The facts of the headline give no points: it names the work, and the lines prove the summary.
    opening = [
        PlannedLine(section=text.section, source=text.text, fact_ids=text.fact_ids)
        for text in (headline, summary)
        if text
    ]
    practice = [fact for fact in ranked if fact.kind in PRACTICE_KINDS]
    found = _skills(practice, requirements, coverage)
    skills = found[: max(_fewest_skills(found), MAX_SKILLS_WITH_ROOM)]
    if skills:
        opening.append(skills_line(skills))

    shown: Counter[_Shown] = Counter()
    kept = {
        fact.id
        for fact in (
            *(line for job in jobs for line in _standouts(job, support, shown)),
            *_best_projects(projects, support, shown),
            *by_section[Section.EDUCATION],
            *by_section[Section.CREDENTIALS][:MAX_CREDENTIALS],
            *by_section[Section.LANGUAGES],
        )
    }
    musts = {
        requirement.id for requirement in requirements if requirement.kind is RequirementKind.MUST
    }
    kept |= _missing_evidence(
        usable, [item for item in coverage if item.requirement_id in musts], kept
    )

    return Selection(
        lines=(
            *opening,
            *(
                PlannedLine(
                    section=section,
                    source=" ".join(chosen[fact.id].text.split()),
                    fact_ids=(fact.id,),
                    variant_ids=(chosen[fact.id].id,),
                )
                for section in Section
                for fact in by_section[section]
                if fact.id in kept
            ),
        ),
        skills=tuple(skills),
        without_variant=tuple(fact for fact in ranked if fact.id not in chosen),
        left_out=tuple(
            fact
            for fact in usable
            if fact.id not in kept and (points[fact.id] > 0 or fact.kind not in WORK_KINDS)
        ),
    )


def restore_texts(
    lines: Sequence[DraftLine], approved: Mapping[int, str], count_pages: PageCounter
) -> Set[int]:
    """Which lines can take their approved text back without making the CV longer.

    `approved` has that text by the position of the line. The lines are tried in the order of the
    CV, so when there is not room for all of them, the ones that are read first win.
    """
    current = list(lines)
    pages = count_pages(current)
    restored: set[int] = set()
    for position, text in sorted(approved.items()):
        trial = list(current)
        trial[position] = current[position].model_copy(update={"text": text})
        if count_pages(trial) <= pages:
            current = trial
            restored.add(position)
    return restored


def shortest_skills(skills: Sequence[Skill]) -> Sequence[Skill]:
    """The list that the page is measured with. The other names only take the room left over."""
    return skills[: _fewest_skills(skills)]


def fit_skills(
    skills: Sequence[Skill], others: Sequence[DraftLine], count_pages: PageCounter
) -> Sequence[Skill]:
    """The skills to print next to the final text of the other lines.

    As many as fit without making the CV longer than it is with the fewest. Removing names from a
    list that passed the checks cannot add a claim to it.
    """

    def pages(count: int) -> int:
        line = skills_line(skills[:count])
        return count_pages([line.with_text(line.source), *others])

    fewest = _fewest_skills(skills)
    count = len(skills)
    while count > fewest and pages(count) > pages(fewest):
        count -= 1
    return skills[:count]


def _fewest_skills(skills: Sequence[Skill]) -> int:
    return min(len(skills), max(MAX_SKILLS, sum(skill.requested for skill in skills)))


def skills_line(skills: Sequence[Skill]) -> PlannedLine:
    return PlannedLine(
        section=Section.SKILLS,
        source=SKILL_SEPARATOR.join(skill.name for skill in skills),
        fact_ids=tuple(dict.fromkeys(skill.fact_id for skill in skills)),
    )


def _phrasings(
    facts: Iterable[Fact],
    variants: Iterable[FactVariant],
    requirements: Iterable[PostingRequirement],
    language: Language,
    angles: Sequence[Angle],
) -> Mapping[UUID, FactVariant]:
    """The approved variant to use for each fact that has one in the language.

    The one that names more of the technologies of the posting, and then the one for the role.
    """
    requested = {name.casefold() for item in requirements for name in item.technologies}
    options: defaultdict[UUID, list[FactVariant]] = defaultdict(list)
    for variant in variants:
        if variant.approved_at is not None and variant.language is language:
            options[variant.fact_id].append(variant)

    def preference(fact: Fact, variant: FactVariant) -> tuple[object, ...]:
        return -len(_named(fact, variant.text, requested)), angles.index(variant.angle), variant.id

    return {
        fact.id: min(options[fact.id], key=lambda variant: preference(fact, variant))
        for fact in facts
        if fact.id in options
    }


def _best_points(
    requirements: Sequence[PostingRequirement],
    coverage: Iterable[RequirementCoverage],
) -> Mapping[UUID, int]:
    """The points of the best requirement that each fact supports."""
    kinds = {requirement.id: requirement.kind for requirement in requirements}
    points: defaultdict[UUID, int] = defaultdict(int)
    for item in coverage:
        for fact_id in item.fact_ids:
            earned = _POINTS[kinds[item.requirement_id], item.status]
            points[fact_id] = max(points[fact_id], earned)
    return points


def _support(
    facts: Iterable[Fact],
    chosen: Mapping[UUID, FactVariant],
    requirements: Iterable[PostingRequirement],
    coverage: Iterable[RequirementCoverage],
    summary: RoleText | None,
) -> Mapping[UUID, Sequence[_Proof]]:
    """What each fact proves, and which of the requested technologies its line names.

    The CV has to prove what its summary says too, so each fact that the summary cites counts as one
    more requirement. The summary is written for a role and not for this posting, so it does not
    weigh more than a nice-to-have.
    """
    known = {fact.id: fact for fact in facts}
    asked = {requirement.id: requirement for requirement in requirements}
    support: defaultdict[UUID, list[_Proof]] = defaultdict(list)
    for item in coverage:
        requirement = asked[item.requirement_id]
        requested = {name.casefold() for name in requirement.technologies}
        for fact_id in item.fact_ids:
            if fact_id not in known:
                continue
            text = chosen[fact_id].text if fact_id in chosen else ""
            support[fact_id].append(
                _Proof(
                    claim_id=item.requirement_id,
                    points=_POINTS[requirement.kind, item.status],
                    must=requirement.kind is RequirementKind.MUST,
                    names_technologies=bool(requested),
                    technologies=_named(known[fact_id], text, requested),
                )
            )
    # A claim of its own, so that it counts even when a requirement or the summary names the fact.
    for fact in known.values():
        if fact.highlight:
            support[fact.id].append(
                _Proof(
                    claim_id=uuid5(fact.id, "highlight"),
                    points=HIGHLIGHT_POINTS,
                    must=False,
                    names_technologies=False,
                    technologies=frozenset(),
                )
            )
    for fact_id in summary.fact_ids if summary else ():
        support[fact_id].append(
            _Proof(
                claim_id=fact_id,
                points=_POINTS[RequirementKind.NICE, CoverageStatus.COVERED],
                must=False,
                names_technologies=False,
                technologies=frozenset(),
            )
        )
    return support


def _named(fact: Fact, text: str, requested: Set[str]) -> frozenset[str]:
    """The requested technologies of the fact that the text names, by any of their names."""
    return frozenset(
        technology.name
        for technology in fact.technologies
        if any(name.casefold() in requested for name in technology_names([technology]))
        and find_names(text, technology_names([technology]))
    )


def _value(fact: Fact, support: Mapping[UUID, Sequence[_Proof]], shown: Counter[_Shown]) -> float:
    """What a line adds to the ones that are already in the CV.

    Each time that something was shown, one more proof of it is worth half. Otherwise five lines
    about the same strength would leave out the only one about another.

    In a requirement that names technologies, what counts is the least shown one that the line
    names: "React and MySQL" is not fully shown by five lines about React. A line that names none of
    them is worth half, because whoever reads the CV cannot see the proof.
    """

    def worth(proof: _Proof) -> float:
        if proof.technologies:
            times = min(shown[proof.claim_id, name] for name in proof.technologies)
        else:
            times = shown[proof.claim_id, None] + proof.names_technologies
        return proof.points / 2.0**times

    return sum(worth(proof) for proof in support.get(fact.id, ()))


def _show(fact: Fact, support: Mapping[UUID, Sequence[_Proof]], shown: Counter[_Shown]) -> None:
    for proof in support.get(fact.id, ()):
        shown.update((proof.claim_id, name) for name in (None, *proof.technologies))


def _standouts(
    job: Sequence[Fact], support: Mapping[UUID, Sequence[_Proof]], shown: Counter[_Shown]
) -> list[Fact]:
    """The lines of a job that add the most, one at a time. `shown` counts them."""
    left = list(job)
    lines: list[Fact] = []
    while left and len(lines) < MAX_LINES_PER_JOB:
        # In a tie, the first one, which has the best rank.
        best = max(left, key=lambda fact: _value(fact, support, shown))
        if not support.get(best.id) and len(lines) >= MIN_LINES_PER_JOB:
            break
        left.remove(best)
        lines.append(best)
        _show(best, support, shown)
    return lines


def _best_projects(
    projects: Sequence[Sequence[Fact]],
    support: Mapping[UUID, Sequence[_Proof]],
    shown: Counter[_Shown],
) -> list[Fact]:
    """The projects that add the most to what the jobs already show.

    First, the ones that name a technology of a must-have that no line names yet. Points cannot
    guarantee it, because several proofs of what the jobs show can add up to more.
    """

    def added(project: Sequence[Fact]) -> tuple[int, float]:
        seen = {name for _, name in shown}
        new = {
            name
            for fact in project[:MAX_LINES_PER_PROJECT]
            for proof in support.get(fact.id, ())
            if proof.must
            for name in proof.technologies - seen
        }
        return len(new), max(_value(fact, support, shown) for fact in project)

    left = list(projects)
    lines: list[Fact] = []
    for _ in range(min(MAX_PROJECTS, len(projects))):
        best = max(left, key=added)
        left.remove(best)
        for fact in best[:MAX_LINES_PER_PROJECT]:
            lines.append(fact)
            _show(fact, support, shown)
    return lines


def _missing_evidence(
    usable: Sequence[Fact], coverage: Iterable[RequirementCoverage], kept: set[UUID]
) -> set[UUID]:
    """The best fact of each supported requirement that the CV would say nothing about.

    The limits are there to avoid repetition, and this is not repetition. A project is weaker
    evidence than a job, so it does not stand in for one that shows the same.
    """
    missing: set[UUID] = set()
    for item in coverage:
        evidence = [fact for fact in usable if fact.id in item.fact_ids]
        if any(fact.kind in WORK_KINDS for fact in evidence):
            evidence = [fact for fact in evidence if fact.kind is not FactKind.PROJECT]
        if evidence and not any(fact.id in kept | missing for fact in evidence):
            missing.add(evidence[0].id)
    return missing


def _by_heading(ranked: Sequence[Fact]) -> list[list[Fact]]:
    """The facts of each job or project, the one with the most relevant fact first."""
    groups: defaultdict[tuple[object, ...], list[Fact]] = defaultdict(list)
    for fact in ranked:
        # The same grouping as the renderer: other dates or another title are another job.
        groups[fact.organization, fact.title, fact.start_date, fact.end_date].append(fact)
    return list(groups.values())


def _skills(
    practice: Sequence[Fact],
    requirements: Sequence[PostingRequirement],
    coverage: Iterable[RequirementCoverage],
) -> list[Skill]:
    """The technologies used at work or in projects, the ones that the posting names first.

    The rest are ordered by how many facts use them plus the points of the best requirement that
    one of those facts supports. A posting often asks for "automated tests" without naming a tool,
    and the tools are in the facts behind that requirement.

    A technology of a course goes with the course, where nobody can take it for experience. Names
    need no translation, so facts without an approved variant count too.
    """
    # Each technology cites its most relevant fact, and a job is better evidence than a project.
    # Sorting keeps the order of relevance inside each group.
    practice = sorted(practice, key=lambda fact: fact.kind is FactKind.PROJECT)
    evidence: dict[str, Fact] = {}
    uses: defaultdict[str, int] = defaultdict(int)
    technologies: dict[str, Technology] = {}
    # By the best requirement that a fact supports, and not by the sum: a tool for the only
    # requirement about tests matters as much as one that is used everywhere.
    support = _best_points(requirements, coverage)
    relevance: defaultdict[str, int] = defaultdict(int)
    for fact in practice:
        for technology in fact.technologies:
            technologies[technology.name] = technology
            evidence.setdefault(technology.name, fact)
            uses[technology.name] += 1
            relevance[technology.name] = max(relevance[technology.name], support[fact.id])

    requested = [
        name
        for kind in (RequirementKind.MUST, RequirementKind.NICE)
        for requirement in requirements
        if requirement.kind is kind
        for name in requirement.technologies
    ]
    spelled: dict[str, str] = {}
    for request in requested:
        for name, technology in technologies.items():
            for known in (name, *technology.aliases):
                if known.casefold() == request.casefold():
                    # As the posting spells it, because that is what an ATS looks for.
                    spelled.setdefault(name, known)
    others = sorted(
        technologies.keys() - spelled.keys(),
        # In a tie, the ones used at work go first.
        key=lambda name: (
            -relevance[name] - uses[name],
            evidence[name].kind is FactKind.PROJECT,
            name,
        ),
    )
    return [
        Skill(spelled.get(name, name), evidence[name].id, requested=name in spelled)
        for name in (*spelled, *others)
    ]
