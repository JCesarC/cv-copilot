from collections.abc import Sequence
from datetime import date
from math import ceil
from typing import Any
from uuid import UUID, uuid4

import pytest

from copilot.domain import (
    Angle,
    CoverageStatus,
    DatePrecision,
    DraftLine,
    Fact,
    FactKind,
    FactSource,
    FactVariant,
    Language,
    PostingRequirement,
    RequirementCoverage,
    RequirementKind,
    Role,
    Section,
    Technology,
)
from copilot.pipeline.selection import (
    MAX_CREDENTIALS,
    MAX_LINES_PER_JOB,
    MAX_LINES_PER_JOB_WITH_ROOM,
    MAX_LINES_PER_PROJECT,
    MAX_PROJECTS,
    MAX_PROJECTS_WITH_ROOM,
    MAX_SKILLS,
    MAX_SKILLS_WITH_ROOM,
    MIN_LINES_PER_JOB,
    PageCounter,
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
    count_pages: PageCounter = lambda lines: len(lines),
) -> Selection:
    """Each `support` is one requirement and its only fact. `asked` are technologies.

    Unless a test gives room, every line takes a page, so nothing goes over the first limits.
    """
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
        count_pages=count_pages,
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


def room_for(lines: int) -> PageCounter:
    """Pages that hold this many lines."""
    return lambda found: ceil(len(found) / lines)


ONE_PAGE: PageCounter = lambda lines: 1  # noqa: E731


def supported_by_all(facts: Sequence[Fact]) -> dict[str, Any]:
    """One requirement that every fact supports, so none of them is its only evidence."""
    requirement = PostingRequirement(id=uuid4(), kind=MUST, text="Text", technologies=())
    return {
        "requirements": [requirement],
        "coverage": [
            RequirementCoverage(
                requirement_id=requirement.id,
                status=COVERED,
                rationale="Because.",
                fact_ids=tuple(fact.id for fact in facts),
            )
        ],
    }


def select_similar(
    facts: Sequence[Fact], count_pages: PageCounter, others: Sequence[Fact] = ()
) -> Selection:
    """Every one of `facts` supports the same requirement, and `others` support none."""
    return select_lines(
        facts=[*facts, *others],
        variants=[phrase(fact) for fact in (*facts, *others)],
        **supported_by_all(facts),
        language=Language.EN,
        role=Role.BACKEND,
        count_pages=count_pages,
    )


@pytest.mark.parametrize(
    ("count_pages", "expected"),
    [
        (room_for(1), MAX_LINES_PER_JOB),
        (room_for(MAX_LINES_PER_JOB), MAX_LINES_PER_JOB),
        (room_for(MAX_LINES_PER_JOB + 2), MAX_LINES_PER_JOB + 2),
        # It fills the last page that the CV already needs, not only the first one.
        (room_for(MAX_LINES_PER_JOB - 1), MAX_LINES_PER_JOB_WITH_ROOM),
        (ONE_PAGE, MAX_LINES_PER_JOB_WITH_ROOM),
    ],
    ids=["no room", "full page", "room for two", "second page", "a lot of room"],
)
def test_a_job_gets_more_lines_only_if_the_page_has_room(
    count_pages: PageCounter, expected: int
) -> None:
    facts = [make_fact(f"fact {number}") for number in range(10)]

    selection = select_similar(facts, count_pages)

    assert len(texts(selection)) == expected
    assert len(selection.left_out) == len(facts) - expected


def test_a_line_that_does_not_fit_leaves_its_place_to_a_shorter_one() -> None:
    facts = [make_fact(name) for name in "abcde"]
    long, short = make_fact("long " * 20), make_fact("short")
    page = 40

    selection = select_lines(
        facts=[*facts, long, short],
        # The angle puts the long one before the short one.
        variants=[*map(phrase, facts), phrase(long, Angle.ANY), phrase(short, Angle.AI)],
        **supported_by_all([*facts, long, short]),
        language=Language.EN,
        role=Role.BACKEND,
        count_pages=lambda lines: ceil(sum(len(line.text) for line in lines) / page),
    )

    assert "short" in texts(selection)
    assert [fact.summary for fact in selection.left_out] == [long.summary]


def test_room_is_not_filled_with_work_that_the_posting_does_not_ask_for() -> None:
    facts = [make_fact(f"fact {number}") for number in range(8)]

    selection = select(facts, (MUST, COVERED, facts[0]), count_pages=ONE_PAGE)

    assert len(texts(selection)) == MIN_LINES_PER_JOB
    assert selection.left_out == ()


def test_the_only_evidence_of_a_requirement_appears_even_without_room() -> None:
    strong = [make_fact(f"strong {number}") for number in range(MAX_LINES_PER_JOB)]
    only = make_fact("only evidence")

    selection = select(
        [*strong, only],
        *((MUST, COVERED, fact) for fact in strong),
        (NICE, PARTIAL, only),
    )

    assert texts(selection)[-1] == "only evidence"
    assert len(texts(selection)) == MAX_LINES_PER_JOB + 1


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

    assert selection == Selection(lines=(), skills=(), pages=0, without_variant=(), left_out=())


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


def test_more_projects_appear_only_if_the_page_has_room() -> None:
    projects = [make_fact(f"project {n}", FactKind.PROJECT, title=f"P{n}") for n in range(7)]

    full, roomy = select(projects), select(projects, count_pages=ONE_PAGE)

    assert len(texts(full, Section.PROJECTS)) == MAX_PROJECTS
    assert len(texts(roomy, Section.PROJECTS)) == MAX_PROJECTS_WITH_ROOM
    assert len(roomy.left_out) == 2


def many_tools(prefix: str, count: int = MAX_SKILLS + 5) -> tuple[Technology, ...]:
    return tuple(Technology(name=f"{prefix}{number:02}") for number in range(count))


def fitted(selection: Selection, room: int) -> list[str]:
    """The skills to print if the page has room for this many letters."""
    found = fit_skills(
        selection.skills, [], pages=1, count_pages=lambda lines: ceil(len(lines[0].text) / room)
    )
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


def test_projects_that_the_posting_does_not_ask_for_take_the_room_last() -> None:
    tools = many_tools("Tool", MAX_SKILLS + 1)
    facts = [make_fact(f"fact {n}", technologies=tools) for n in range(MAX_LINES_PER_JOB + 1)]
    projects = [
        make_fact(f"project {n}", FactKind.PROJECT, title=f"P{n}") for n in range(MAX_PROJECTS + 1)
    ]
    base = MAX_LINES_PER_JOB + MAX_SKILLS + MAX_PROJECTS

    def used(lines: Sequence[DraftLine]) -> int:
        names = next(line.text for line in lines if line.section == Section.SKILLS)
        return len(lines) - 1 + len(names.split(", "))

    def with_room(room: int) -> tuple[int, int]:
        selection = select_similar(
            facts, lambda lines: 1 if used(lines) <= base + room else 2, others=projects
        )
        return len(texts(selection)), len(texts(selection, Section.PROJECTS))

    assert with_room(0) == (MAX_LINES_PER_JOB, MAX_PROJECTS)
    assert with_room(1) == (MAX_LINES_PER_JOB + 1, MAX_PROJECTS)
    # The second place is for one more skill.
    assert with_room(2) == (MAX_LINES_PER_JOB + 1, MAX_PROJECTS)
    assert with_room(3) == (MAX_LINES_PER_JOB + 1, MAX_PROJECTS + 1)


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
