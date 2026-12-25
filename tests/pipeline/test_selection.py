from collections.abc import Mapping, Sequence
from datetime import date
from math import ceil
from typing import Any
from uuid import UUID, uuid4

import pytest

from copilot.domain import (
    Angle,
    CoverageStatus,
    DatePrecision,
    Fact,
    FactKind,
    FactSource,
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
from copilot.pipeline.selection import (
    MAX_CREDENTIALS,
    MAX_LINES_PER_JOB,
    MAX_LINES_PER_PROJECT,
    MAX_PROJECTS,
    MAX_SKILLS,
    MAX_SKILLS_WITH_ROOM,
    MIN_LINES_PER_JOB,
    Selection,
    fit_skills,
    select_lines,
)
from evals.sample import NOW

MUST, NICE = RequirementKind.MUST, RequirementKind.NICE
COVERED, PARTIAL = CoverageStatus.COVERED, CoverageStatus.PARTIAL
AWS = Technology(name="Amazon Web Services", aliases=("AWS",))
PYTHON, DOCKER, GO = (Technology(name=name) for name in ("Python", "Docker", "Go"))


def make_fact(name: str, kind: FactKind = FactKind.ACHIEVEMENT, **changes: Any) -> Fact:
    values: dict[str, Any] = {
        "id": uuid4(),
        "kind": kind,
        "language": Language.EN,
        "organization": "Acme",
        "title": "Engineer",
        "start_date": date(2022, 1, 1),
        "date_precision": DatePrecision.YEAR,
        "summary": name,
        "source": FactSource.IMPORT,
        "verified_at": NOW,
    }
    return Fact(**values | changes)


def phrase(fact: Fact, angle: Angle = Angle.BACKEND, **changes: Any) -> FactVariant:
    values: dict[str, Any] = {
        "id": uuid4(),
        "fact_id": fact.id,
        "language": Language.EN,
        "angle": angle,
        "text": fact.summary,
        "approved_at": NOW,
    }
    return FactVariant(**values | changes)


Support = tuple[RequirementKind, CoverageStatus, Fact]


def select(
    facts: Sequence[Fact],
    *support: Support,
    variants: Sequence[FactVariant] | None = None,
    asked: Sequence[tuple[RequirementKind, str]] = (),
    language: Language = Language.EN,
    role: Role = Role.BACKEND,
) -> Selection:
    """Each `support` is one requirement and its only fact. `asked` are technologies."""
    requirements, coverage = [], []
    for kind, status, fact in support:
        id_ = uuid4()
        requirements.append(PostingRequirement(id=id_, kind=kind, text="Text", technologies=()))
        coverage.append(
            RequirementCoverage(
                requirement_id=id_, status=status, rationale="Because.", fact_ids=(fact.id,)
            )
        )
    requirements += [
        PostingRequirement(id=uuid4(), kind=kind, text=name, technologies=(name,))
        for kind, name in asked
    ]
    return select_lines(
        facts=facts,
        variants=[phrase(fact) for fact in facts] if variants is None else variants,
        requirements=requirements,
        coverage=coverage,
        language=language,
        role=role,
    )


def texts(selection: Selection, section: Section = Section.EXPERIENCE) -> list[str]:
    return [line.source for line in selection.lines if line.section is section]


def test_what_the_posting_asks_for_goes_first() -> None:
    nice, must, partial, both = (make_fact(name) for name in ("nice", "must", "partial", "both"))

    selection = select(
        [partial, nice, must, both],
        (NICE, PARTIAL, partial),
        (NICE, COVERED, nice),
        (MUST, COVERED, must),
        (MUST, COVERED, both),
        (NICE, COVERED, both),
    )

    assert texts(selection) == ["both", "must", "nice", "partial"]


def test_a_job_has_a_maximum_of_lines() -> None:
    facts = [make_fact(f"fact {number}") for number in range(MAX_LINES_PER_JOB + 3)]
    requirement = PostingRequirement(id=uuid4(), kind=MUST, text="Text", technologies=())
    coverage = RequirementCoverage(
        requirement_id=requirement.id,
        status=COVERED,
        rationale="Because.",
        fact_ids=tuple(fact.id for fact in facts),
    )

    selection = select_lines(
        facts=facts,
        variants=[phrase(fact) for fact in facts],
        requirements=[requirement],
        coverage=[coverage],
        language=Language.EN,
        role=Role.BACKEND,
    )

    assert len(texts(selection)) == MAX_LINES_PER_JOB
    assert len(selection.left_out) == 3


def test_a_job_shows_different_strengths_before_repeating_one() -> None:
    # Every "api" line supports the same three requirements, and "react" supports another one.
    apis = [make_fact(f"api {number}") for number in range(MAX_LINES_PER_JOB + 1)]
    react = make_fact("react")
    three = [
        PostingRequirement(id=uuid4(), kind=NICE, text="Text", technologies=()) for _ in range(3)
    ]
    other = PostingRequirement(id=uuid4(), kind=NICE, text="Text", technologies=())
    support = [*((item, apis) for item in three), (other, [react])]

    selection = select_lines(
        facts=[*apis, react],
        variants=[phrase(fact) for fact in (*apis, react)],
        requirements=[*three, other],
        coverage=[
            RequirementCoverage(
                requirement_id=item.id,
                status=COVERED,
                rationale="Because.",
                fact_ids=tuple(fact.id for fact in facts),
            )
            for item, facts in support
        ],
        language=Language.EN,
        role=Role.BACKEND,
    )

    # By points alone, "react" is the last of seven and stays out. It is still printed last.
    assert len(texts(selection)) == MAX_LINES_PER_JOB
    assert texts(selection)[-1] == "react"


def test_work_that_the_posting_does_not_ask_for_does_not_fill_the_job() -> None:
    facts = [make_fact(f"fact {number}") for number in range(8)]

    selection = select(facts, (MUST, COVERED, facts[0]))

    assert len(texts(selection)) == MIN_LINES_PER_JOB
    assert selection.left_out == ()


@pytest.mark.parametrize(("kind", "lines"), [(MUST, 1), (NICE, 0)])
def test_only_a_must_goes_over_the_limit_to_show_its_only_evidence(
    kind: RequirementKind, lines: int
) -> None:
    strong = [make_fact(f"strong {number}") for number in range(MAX_LINES_PER_JOB)]
    only = make_fact("only evidence")

    selection = select(
        [*strong, only], *((MUST, COVERED, fact) for fact in strong), (kind, PARTIAL, only)
    )

    assert texts(selection).count("only evidence") == lines
    assert len(texts(selection)) == MAX_LINES_PER_JOB + lines
    assert len(selection.left_out) == 1 - lines


def test_a_project_does_not_replace_the_job_that_shows_a_must() -> None:
    strong = [make_fact(f"strong {number}") for number in range(MAX_LINES_PER_JOB)]
    at_work = make_fact("at work")
    project = make_fact("project", FactKind.PROJECT, title="Project")
    facts = [*strong, at_work, project]
    evidence = [*([fact] for fact in strong), [project, at_work]]
    requirements = [
        PostingRequirement(id=uuid4(), kind=MUST, text="Text", technologies=()) for _ in evidence
    ]

    selection = select_lines(
        facts=facts,
        variants=[phrase(fact) for fact in facts],
        requirements=requirements,
        coverage=[
            RequirementCoverage(
                requirement_id=requirement.id,
                status=PARTIAL if at_work in shown else COVERED,
                rationale="Because.",
                fact_ids=tuple(fact.id for fact in shown),
            )
            for requirement, shown in zip(requirements, evidence, strict=True)
        ],
        language=Language.EN,
        role=Role.BACKEND,
    )

    assert texts(selection, Section.PROJECTS) == ["project"]
    assert "at work" in texts(selection)


def select_proofs(
    facts: Sequence[Fact],
    *proofs: tuple[RequirementKind, tuple[str, ...], Sequence[Fact]],
    lines: Mapping[str, str] | None = None,
    summary: RoleText | None = None,
) -> Selection:
    """Each proof is a requirement with the technologies that it names and its facts.

    `lines` has the approved text of the facts whose line says more than their name.
    """
    requirements = [
        PostingRequirement(id=uuid4(), kind=kind, text="Text", technologies=names)
        for kind, names, _ in proofs
    ]
    return select_lines(
        facts=facts,
        variants=[
            phrase(fact, text=(lines or {}).get(fact.summary, fact.summary)) for fact in facts
        ],
        requirements=requirements,
        coverage=[
            RequirementCoverage(
                requirement_id=requirement.id,
                status=COVERED,
                rationale="Because.",
                fact_ids=tuple(fact.id for fact in shown),
            )
            for requirement, (_, _, shown) in zip(requirements, proofs, strict=True)
        ],
        language=Language.EN,
        role=Role.BACKEND,
        summary=summary,
    )


def test_a_line_that_does_not_name_the_technology_is_weaker_proof() -> None:
    strong = [make_fact(f"strong {number}") for number in range(MAX_LINES_PER_JOB - 1)]
    silent = make_fact("silent", technologies=(AWS,))
    visible = make_fact("visible")

    selection = select_proofs(
        [*strong, silent, visible],
        *((MUST, (), [fact]) for fact in strong),
        (NICE, ("AWS",), [silent]),
        (NICE, (), [silent]),
        (NICE, (), [visible]),
        (NICE, (), [visible]),
    )

    # By points alone they are a tie. The line of "silent" says nothing about AWS.
    assert "visible" in texts(selection)
    assert "silent" not in texts(selection)

    named = select_proofs(
        [*strong, silent, visible],
        *((MUST, (), [fact]) for fact in strong),
        (NICE, ("AWS",), [silent]),
        (NICE, (), [silent]),
        (NICE, (), [visible]),
        lines={"silent": "Moved the services to Amazon Web Services"},
    )

    assert "Moved the services to Amazon Web Services" in texts(named)
    assert "visible" not in texts(named)


def test_each_technology_of_a_requirement_is_shown_apart() -> None:
    # The requirement asks for Python and Docker. The job shows Python, and only a project, Docker.
    jobs = [make_fact(f"Python {number}", technologies=(PYTHON,)) for number in range(3)]
    docker = make_fact("docker", FactKind.PROJECT, title="Docker", technologies=(DOCKER,))
    others = [make_fact(f"other {n}", FactKind.PROJECT, title=f"Other {n}") for n in range(2)]

    selection = select_proofs(
        [*jobs, docker, *others],
        (MUST, ("Python", "Docker"), [*jobs, docker]),
        *((NICE, (), [other]) for other in others),
        lines={"docker": "Packed the app with Docker"},
    )

    assert "Packed the app with Docker" in texts(selection, Section.PROJECTS)


def test_a_project_with_a_must_technology_that_no_line_names_goes_first() -> None:
    job = make_fact("Python job", technologies=(PYTHON,))
    docker = make_fact("Docker project", FactKind.PROJECT, title="Docker", technologies=(DOCKER,))
    repeated = [
        make_fact(f"Python {n}", FactKind.PROJECT, title=f"P{n}", technologies=(PYTHON,))
        for n in range(MAX_PROJECTS)
    ]

    selection = select_proofs(
        [job, docker, *repeated],
        (MUST, ("Python", "Docker"), [job, docker, *repeated]),
        *((NICE, (), repeated) for _ in range(3)),
    )

    # The others are worth more points, for things that the job or the first of them shows.
    found = texts(selection, Section.PROJECTS)
    assert len(found) == MAX_PROJECTS
    assert "Docker project" in found


def test_what_the_summary_says_gets_a_line_unless_a_must_needs_it() -> None:
    musts = [make_fact(f"must {number}") for number in range(MAX_LINES_PER_JOB - 1)]
    told, better = make_fact("told"), make_fact("better")
    facts = [*musts, told, better]
    proofs = [
        *((kind, (), [fact]) for fact in musts for kind in (MUST, NICE)),
        (NICE, (), [told]),
        (NICE, (), [better]),
        (NICE, ("AWS",), [better]),
    ]
    summary = RoleText(
        section=Section.SUMMARY,
        id=uuid4(),
        role=Role.BACKEND,
        language=Language.EN,
        text="Engineer.",
        fact_ids=(told.id,),
        approved_at=NOW,
    )

    assert "better" in texts(select_proofs(facts, *proofs))
    with_summary = texts(select_proofs(facts, *proofs, summary=summary))
    assert "told" in with_summary
    assert "better" not in with_summary

    # One more must takes the last place: the summary was not written for this posting.
    needed = make_fact("needed")
    more = [(MUST, (), [needed]), (NICE, (), [needed])]
    full = texts(select_proofs([*facts, needed], *proofs, *more, summary=summary))
    assert "needed" in full
    assert "told" not in full


def test_a_job_without_relevant_facts_still_appears() -> None:
    old = [
        make_fact(f"old {number}", organization="Globex", end_date=date(2023, 1, 1))
        for number in range(4)
    ]
    new = make_fact("new")

    selection = select([*old, new], (MUST, COVERED, new))

    assert texts(selection)[0] == "new"
    assert len(texts(selection)) == 1 + MIN_LINES_PER_JOB


@pytest.mark.parametrize(
    ("role", "first", "second"),
    [
        (Role.SOFTWARE, "any", "backend"),
        (Role.BACKEND, "backend", "any"),
        (Role.CLOUD, "cloud", "any"),
        (Role.AI, "ai", "any"),
        (Role.FULL_STACK, "full_stack", "any"),
    ],
)
def test_each_fact_uses_the_phrasing_of_the_role(role: Role, first: str, second: str) -> None:
    fact = make_fact("fact")
    variants = [phrase(fact, angle, text=angle.value) for angle in Angle]
    others = [variant for variant in variants if variant.text != first]

    assert texts(select([fact], variants=variants, role=role)) == [first]
    assert texts(select([fact], variants=others, role=role)) == [second]


def test_the_phrasing_that_names_what_the_posting_asks_for_wins() -> None:
    fact = make_fact("fact", technologies=(PYTHON, AWS))
    variants = [
        phrase(fact, Angle.BACKEND, text="Built a service in Python"),
        phrase(fact, Angle.CLOUD, text="Built a service on Amazon Web Services"),
    ]

    # The posting can use another name of the technology.
    assert texts(select([fact], variants=variants, asked=[(MUST, "aws")])) == [variants[1].text]
    assert texts(select([fact], variants=variants, asked=[(MUST, "Go")])) == [variants[0].text]


def test_facts_without_an_approved_variant_in_the_language_are_left_out_and_listed() -> None:
    ready, pending, english = (make_fact(name) for name in ("ready", "pending", "english"))
    variants = [
        phrase(ready, language=Language.ES),
        phrase(pending, language=Language.ES, approved_at=None),
        phrase(english),
    ]

    selection = select([ready, pending, english], variants=variants, language=Language.ES)

    assert texts(selection) == ["ready"]
    assert {fact.summary for fact in selection.without_variant} == {"pending", "english"}


def test_unverified_facts_are_ignored() -> None:
    selection = select([make_fact("fact", verified_at=None)])

    assert selection == Selection(lines=(), skills=(), without_variant=(), left_out=())


def test_every_line_cites_its_fact_and_variant() -> None:
    fact = make_fact("fact", title="Engineer")
    variant = phrase(fact, text="wrapped\n  text")

    (line,) = select([fact], variants=[variant]).lines

    assert line.source == "wrapped text"
    assert line.fact_ids == (fact.id,)
    assert line.variant_ids == (variant.id,)


def test_the_other_sections_follow() -> None:
    degree = make_fact("degree", FactKind.EDUCATION, end_date=date(2024, 1, 1))
    masters = make_fact("masters", FactKind.EDUCATION)
    courses = [
        make_fact(f"course {number}", FactKind.COURSE, title=f"Course {number}")
        for number in range(9)
    ]
    spanish = Fact(
        id=uuid4(),
        kind=FactKind.SPOKEN_LANGUAGE,
        language=Language.EN,
        title="Spanish",
        summary="Spanish",
        source=FactSource.IMPORT,
        verified_at=NOW,
    )

    selection = select([degree, masters, *courses, spanish], (NICE, COVERED, courses[8]))

    assert texts(selection, Section.EDUCATION) == ["masters", "degree"]
    assert texts(selection, Section.CREDENTIALS)[0] == "course 8"
    assert len(texts(selection, Section.CREDENTIALS)) == MAX_CREDENTIALS
    assert texts(selection, Section.LANGUAGES) == ["Spanish"]


def skills(selection: Selection) -> tuple[str, tuple[UUID, ...]]:
    line = selection.lines[0]
    assert line.section is Section.SKILLS
    assert line.variant_ids == ()
    return line.source, line.fact_ids


def test_skills_start_with_what_the_posting_names_as_it_spells_it() -> None:
    first = make_fact("first", technologies=(DOCKER, PYTHON))
    second = make_fact("second", technologies=(PYTHON, AWS, GO))

    selection = select(
        [first, second],
        (MUST, COVERED, second),
        asked=[(NICE, "go"), (MUST, "aws"), (MUST, "Kafka")],
    )

    # Kafka is asked for and is in no fact. Python is used twice, so it goes before Docker.
    assert skills(selection) == ("AWS, Go, Python, Docker", (second.id, first.id))


def test_technologies_of_a_course_are_not_skills() -> None:
    course = make_fact("course", FactKind.COURSE, technologies=(GO,))

    selection = select([course], asked=[(MUST, "Go")])

    assert texts(selection, Section.SKILLS) == []


def test_the_most_relevant_projects_have_their_own_section() -> None:
    projects = [make_fact(f"project {n}", FactKind.PROJECT, title=f"P{n}") for n in range(5)]
    more = [make_fact(f"more {n}", FactKind.PROJECT, title="P4") for n in range(5)]
    job = make_fact("job")

    selection = select([*projects, *more, job], (NICE, COVERED, projects[4]))

    assert texts(selection) == ["job"]
    found = texts(selection, Section.PROJECTS)
    assert found[0] == "project 4"
    assert all(text.startswith("more") for text in found[1:MAX_LINES_PER_PROJECT])
    assert len(found) == MAX_LINES_PER_PROJECT + MAX_PROJECTS - 1


def test_technologies_of_a_project_are_skills_and_a_job_is_better_evidence() -> None:
    project = make_fact("project", FactKind.PROJECT, technologies=(DOCKER, PYTHON, GO))
    other = make_fact("other", FactKind.PROJECT, title="Other", technologies=(DOCKER,))
    job = make_fact("job", technologies=(PYTHON,))

    selection = select([project, other, job], (MUST, COVERED, project), asked=[(MUST, "Go")])

    # Go is asked for. Docker is in two projects, but Python was used at work.
    assert skills(selection) == ("Go, Python, Docker", (project.id, job.id))


def test_projects_show_what_the_jobs_do_not() -> None:
    job = make_fact("job")
    same, new, other = (
        make_fact(name, FactKind.PROJECT, title=name) for name in ("same", "new", "other")
    )
    shared = PostingRequirement(id=uuid4(), kind=MUST, text="Text", technologies=())
    alone = PostingRequirement(id=uuid4(), kind=NICE, text="Text", technologies=())
    third = PostingRequirement(id=uuid4(), kind=NICE, text="Text", technologies=())

    selection = select_lines(
        facts=[job, same, new, other],
        variants=[phrase(fact) for fact in (job, same, new, other)],
        requirements=[shared, alone, third],
        coverage=[
            RequirementCoverage(
                requirement_id=item.id,
                status=status,
                rationale="Because.",
                fact_ids=tuple(fact.id for fact in facts),
            )
            for item, status, facts in (
                (shared, PARTIAL, [job, same]),
                (alone, COVERED, [new]),
                (third, COVERED, [other]),
            )
        ],
        language=Language.EN,
        role=Role.BACKEND,
    )

    # Alone, all three are worth the same. The job already shows what "same" would.
    assert sorted(texts(selection, Section.PROJECTS)) == ["new", "other"]
    assert [fact.summary for fact in selection.left_out] == ["same"]


def many_tools(prefix: str, count: int = MAX_SKILLS + 5) -> tuple[Technology, ...]:
    return tuple(Technology(name=f"{prefix}{number:02}") for number in range(count))


def fitted(selection: Selection, room: int) -> list[str]:
    """The skills to print if the page has room for this many letters."""
    found = fit_skills(selection.skills, [], lambda lines: ceil(len(lines[0].text) / room))
    return [skill.name for skill in found]


@pytest.mark.parametrize(
    ("names", "expected"),
    [(1, MAX_SKILLS), (MAX_SKILLS + 3, MAX_SKILLS + 3), (100, MAX_SKILLS_WITH_ROOM)],
    ids=["no room", "room for three", "a lot of room"],
)
def test_skills_grow_only_if_the_page_has_room(names: int, expected: int) -> None:
    tools = many_tools("Tool", MAX_SKILLS_WITH_ROOM + 5)

    selection = select([make_fact("fact", technologies=tools)])

    assert len(selection.skills) == MAX_SKILLS_WITH_ROOM
    assert fitted(selection, room=names * len("Tool00, ")) == [t.name for t in tools[:expected]]


def test_what_the_posting_names_is_never_cut_from_the_skills() -> None:
    tools = many_tools("Tool")
    fact = make_fact("fact", technologies=(*tools, PYTHON))

    selection = select([fact], asked=[(MUST, tool.name) for tool in tools])

    assert fitted(selection, room=1) == [tool.name for tool in tools]


def test_the_tools_behind_a_requirement_go_before_the_rest() -> None:
    # The posting asks for "automated tests" and names no tool.
    tests = make_fact("tests", technologies=(Technology(name="Zeta Test"),))
    others = [make_fact(f"other {n}", technologies=many_tools("Tool")) for n in range(2)]
    everywhere = [make_fact(f"more {n}", technologies=(PYTHON,)) for n in range(6)]

    source, _ = skills(select([*others, *everywhere, tests], (MUST, COVERED, tests)))

    # The most used one is still ahead: a tool that appears in many facts is a real strength.
    assert source.split(", ")[:3] == ["Python", "Zeta Test", "Tool00"]


def test_the_order_of_the_facts_does_not_change_the_result() -> None:
    facts = [make_fact(f"fact {number}", technologies=(PYTHON, GO)) for number in range(7)]
    variants = [phrase(fact) for fact in facts]

    assert select(facts, variants=variants) == select(facts[::-1], variants=variants[::-1])


def test_a_highlighted_fact_takes_the_place_of_one_with_less_to_add() -> None:
    proven = [make_fact(f"proven {number}") for number in range(MAX_LINES_PER_JOB)]
    support = [(MUST, COVERED, fact) for fact in proven[:-1]] + [(NICE, COVERED, proven[-1])]
    strength = make_fact("strength")

    assert "strength" not in texts(select([*proven, strength], *support))

    marked = strength.model_copy(update={"highlight": True})
    selection = select([*proven, marked], *support)

    assert "strength" in texts(selection)
    assert "proven 4" not in texts(selection)


def test_only_work_and_projects_can_be_highlighted() -> None:
    with pytest.raises(ValueError, match="only work and projects"):
        make_fact("degree", FactKind.EDUCATION, highlight=True)
