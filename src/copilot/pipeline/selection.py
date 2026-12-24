"""Choose the facts of a CV and their order (docs/spec.md, section 6).

Plain rules instead of a model: the same coverage always gives the same CV, and every choice can be
explained. What needs judgment, whether a fact supports a requirement, is already in the coverage.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from copilot.domain import (
    PRACTICE_KINDS,
    Angle,
    CoverageStatus,
    Fact,
    FactKind,
    FactVariant,
    Language,
    PostingRequirement,
    RequirementCoverage,
    RequirementKind,
    Section,
    Summary,
    Technology,
)
from copilot.render import Template

MAX_LINES_PER_JOB = 5
MIN_LINES_PER_JOB = 3
"""A job with little to do with the posting keeps some lines: without them it would be a hole in the
history of the candidate."""
MAX_PROJECTS = 3
MAX_LINES_PER_PROJECT = 3
"""Unlike a job, a project that is missing leaves no hole, so only the most relevant ones appear."""
MAX_CREDENTIALS = 6
MAX_SKILLS = 15

_POINTS = {
    (RequirementKind.MUST, CoverageStatus.COVERED): 4,
    (RequirementKind.MUST, CoverageStatus.PARTIAL): 2,
    (RequirementKind.NICE, CoverageStatus.COVERED): 2,
    (RequirementKind.NICE, CoverageStatus.PARTIAL): 1,
}

_ANGLES = {
    Template.BACKEND: (Angle.BACKEND, Angle.ANY, Angle.FULL_STACK, Angle.CLOUD, Angle.AI),
}
"""Which phrasing of a fact each role template prefers."""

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
    """The approved text. A draft can only shorten or reorder it, and a summary cannot change."""
    fact_ids: tuple[UUID, ...]
    variant_ids: tuple[UUID, ...] = ()


@dataclass(frozen=True)
class Selection:
    lines: tuple[PlannedLine, ...]
    """In the order to print them."""
    without_variant: tuple[Fact, ...]
    """Facts that cannot be used until the maintainer approves a variant in this language."""


def select_lines(
    *,
    facts: Iterable[Fact],
    variants: Iterable[FactVariant],
    requirements: Sequence[PostingRequirement],
    coverage: Iterable[RequirementCoverage],
    language: Language,
    template: Template,
    summary: Summary | None = None,
) -> Selection:
    points = _relevance(requirements, coverage)
    phrasings: defaultdict[UUID, list[FactVariant]] = defaultdict(list)
    for variant in variants:
        if variant.approved_at is not None and variant.language is language:
            phrasings[variant.fact_id].append(variant)
    angles = _ANGLES[template]
    chosen = {
        fact_id: min(options, key=lambda variant: (angles.index(variant.angle), variant.id))
        for fact_id, options in phrasings.items()
    }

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

    ranked = sorted((fact for fact in facts if fact.verified_at is not None), key=rank)
    by_section: defaultdict[Section, list[Fact]] = defaultdict(list)
    for fact in ranked:
        if fact.id in chosen:
            by_section[_SECTIONS[fact.kind]].append(fact)
    by_section[Section.EXPERIENCE] = _best_of_each_job(by_section[Section.EXPERIENCE], points)
    by_section[Section.PROJECTS] = _best_projects(by_section[Section.PROJECTS])
    by_section[Section.EDUCATION].sort(key=lambda fact: fact.end_date or date.max, reverse=True)
    del by_section[Section.CREDENTIALS][MAX_CREDENTIALS:]

    lines = [
        PlannedLine(
            section=section,
            source=" ".join(chosen[fact.id].text.split()),
            fact_ids=(fact.id,),
            variant_ids=(chosen[fact.id].id,),
        )
        for section in Section
        for fact in by_section[section]
    ]
    if skills := _skills([fact for fact in ranked if fact.kind in PRACTICE_KINDS], requirements):
        lines.insert(0, skills)
    if summary:
        opening = PlannedLine(
            section=Section.SUMMARY, source=summary.text, fact_ids=summary.fact_ids
        )
        lines.insert(0, opening)
    return Selection(
        lines=tuple(lines),
        without_variant=tuple(fact for fact in ranked if fact.id not in chosen),
    )


def _relevance(
    requirements: Sequence[PostingRequirement], coverage: Iterable[RequirementCoverage]
) -> Mapping[UUID, int]:
    """Points of each fact: one that supports several requirements gets the points of all."""
    kinds = {requirement.id: requirement.kind for requirement in requirements}
    points: defaultdict[UUID, int] = defaultdict(int)
    for item in coverage:
        for fact_id in item.fact_ids:
            points[fact_id] += _POINTS[kinds[item.requirement_id], item.status]
    return points


def _best_of_each_job(ranked: Sequence[Fact], points: Mapping[UUID, int]) -> list[Fact]:
    return [
        fact
        for job in _by_heading(ranked)
        for position, fact in enumerate(job[:MAX_LINES_PER_JOB])
        if points[fact.id] > 0 or position < MIN_LINES_PER_JOB
    ]


def _best_projects(ranked: Sequence[Fact]) -> list[Fact]:
    projects = _by_heading(ranked)[:MAX_PROJECTS]
    return [fact for project in projects for fact in project[:MAX_LINES_PER_PROJECT]]


def _by_heading(ranked: Sequence[Fact]) -> list[list[Fact]]:
    """The facts of each job or project, the one with the most relevant fact first."""
    groups: defaultdict[tuple[object, ...], list[Fact]] = defaultdict(list)
    for fact in ranked:
        # The same grouping as the renderer: other dates or another title are another job.
        groups[fact.organization, fact.title, fact.start_date, fact.end_date].append(fact)
    return list(groups.values())


def _skills(
    practice: Sequence[Fact], requirements: Sequence[PostingRequirement]
) -> PlannedLine | None:
    """List the technologies used at work or in projects, the ones that the posting names first.

    A technology of a course goes with the course, where nobody can take it for experience. Names
    need no translation, so facts without an approved variant count too.
    """
    # Each technology cites its most relevant fact, and a job is better evidence than a project.
    # Sorting keeps the order of relevance inside each group.
    practice = sorted(practice, key=lambda fact: fact.kind is FactKind.PROJECT)
    evidence: dict[str, Fact] = {}
    uses: defaultdict[str, int] = defaultdict(int)
    technologies: dict[str, Technology] = {}
    for fact in practice:
        for technology in fact.technologies:
            technologies[technology.name] = technology
            evidence.setdefault(technology.name, fact)
            uses[technology.name] += 1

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
        # If there is no room for all of them, the ones used at work stay.
        key=lambda name: (evidence[name].kind is FactKind.PROJECT, -uses[name], name),
    )
    names = [*spelled, *others][:MAX_SKILLS]
    if not names:
        return None
    return PlannedLine(
        section=Section.SKILLS,
        source=", ".join(spelled.get(name, name) for name in names),
        fact_ids=tuple(dict.fromkeys(evidence[name].id for name in names)),
    )
