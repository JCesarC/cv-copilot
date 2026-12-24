from collections.abc import Sequence
from datetime import date
from typing import Any
from uuid import UUID, uuid4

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
    Section,
    Technology,
)
from copilot.pipeline.selection import (
    MAX_CREDENTIALS,
    MAX_LINES_PER_JOB,
    MAX_LINES_PER_PROJECT,
    MAX_PROJECTS,
    MAX_SKILLS,
    MIN_LINES_PER_JOB,
    Selection,
    select_lines,
)
from copilot.render import Template
from evals.sample import NOW

MUST, NICE = RequirementKind.MUST, RequirementKind.NICE
COVERED, PARTIAL = CoverageStatus.COVERED, CoverageStatus.PARTIAL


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
        template=Template.BACKEND,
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


def test_a_job_keeps_the_relevant_facts_up_to_a_maximum() -> None:
    facts = [make_fact(f"fact {number}") for number in range(8)]

    many = select(facts, *((MUST, COVERED, fact) for fact in facts))
    three = select(facts, *((MUST, COVERED, fact) for fact in facts[:3]))

    assert len(texts(many)) == MAX_LINES_PER_JOB
    assert sorted(texts(three)) == ["fact 0", "fact 1", "fact 2"]


def test_a_job_without_relevant_facts_still_appears() -> None:
    old = [
        make_fact(f"old {number}", organization="Globex", end_date=date(2023, 1, 1))
        for number in range(4)
    ]
    new = make_fact("new")

    selection = select([*old, new], (MUST, COVERED, new))

    assert texts(selection)[0] == "new"
    assert len(texts(selection)) == 1 + MIN_LINES_PER_JOB


def test_each_fact_uses_the_phrasing_of_the_role() -> None:
    fact = make_fact("fact")
    variants = [phrase(fact, angle, text=angle.value) for angle in Angle]

    assert texts(select([fact], variants=variants)) == ["backend"]
    assert texts(select([fact], variants=variants[1:])) == ["any"]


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

    assert selection == Selection(lines=(), without_variant=())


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


AWS = Technology(name="Amazon Web Services", aliases=("AWS",))
PYTHON, DOCKER, GO = (Technology(name=name) for name in ("Python", "Docker", "Go"))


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


def test_skills_have_a_maximum() -> None:
    many = tuple(Technology(name=f"Tool{number}") for number in range(MAX_SKILLS + 5))

    source, _ = skills(select([make_fact("fact", technologies=many)]))

    assert len(source.split(", ")) == MAX_SKILLS


def test_the_order_of_the_facts_does_not_change_the_result() -> None:
    facts = [make_fact(f"fact {number}", technologies=(PYTHON, GO)) for number in range(7)]
    variants = [phrase(fact) for fact in facts]

    assert select(facts, variants=variants) == select(facts[::-1], variants=variants[::-1])
