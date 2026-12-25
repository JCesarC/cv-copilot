from datetime import date

import pytest
from cv_factories import (
    ACME,
    CARRIERS,
    DEGREE,
    FACTS,
    LATENCY,
    LATENCY_ES,
    LINES_EN,
    LINES_ES,
    LOGISTICS,
    NOW,
    PIPELINE,
    PIPELINE_ES,
    PROJECT,
    VARIANTS_ES,
    fact,
    line,
    variant,
)

from copilot.domain import DatePrecision, DraftLine, Fact, FactKind, FactVariant, Language, Section
from copilot.render import RenderError, build_document
from copilot.render.document import CVEntry


def jobs(
    *lines: DraftLine,
    facts: tuple[Fact, ...] = FACTS,
    language: Language = Language.EN,
    variants: tuple[FactVariant, ...] = (),
) -> tuple[CVEntry, ...]:
    (section,) = build_document(lines, facts, language=language, variants=variants).sections
    return section.entries


def test_sections_have_a_fixed_order_and_empty_ones_are_left_out() -> None:
    document = build_document(reversed(LINES_EN), FACTS, language=Language.EN)

    assert [section.heading for section in document.sections] == [
        "Summary",
        "Skills",
        "Experience",
        "Projects",
        "Education",
        "Certifications and courses",
    ]
    assert document.spoken_languages == ("English: professional working proficiency",)
    spanish = build_document(LINES_ES, FACTS, language=Language.ES, variants=VARIANTS_ES)
    assert [section.heading for section in spanish.sections] == [
        "Experiencia",
        "Proyectos",
        "Educación",
        "Certificaciones y cursos",
    ]


def test_job_heading_comes_from_the_facts_and_the_current_job_goes_first() -> None:
    current, previous = jobs(
        line(Section.EXPERIENCE, "Old job", CARRIERS),
        line(Section.EXPERIENCE, "First achievement", PIPELINE),
        line(Section.EXPERIENCE, "Second achievement", LATENCY, PIPELINE),
    )

    assert (current.title, current.organization) == ("Senior Backend Engineer", "Acme Robotics")
    assert [item.text for item in current.items] == ["First achievement", "Second achievement"]
    assert (previous.title, previous.organization) == ("Backend Developer", "Example Logistics")


def test_a_promotion_is_a_separate_job() -> None:
    promoted = fact(
        FactKind.ACHIEVEMENT, **(ACME | {"title": "Tech Lead", "start_date": date(2024, 1, 1)})
    )

    found = jobs(
        line(Section.EXPERIENCE, "Before", LATENCY),
        line(Section.EXPERIENCE, "After", promoted),
        facts=(LATENCY, promoted),
    )

    assert [job.title for job in found] == ["Tech Lead", "Senior Backend Engineer"]


def test_a_localized_title_names_the_whole_job() -> None:
    (job,) = jobs(*LINES_ES[:2], language=Language.ES, variants=VARIANTS_ES)

    assert job.title == "Ingeniera Backend Senior"
    assert [item.text for item in job.items] == [PIPELINE_ES.text, LATENCY_ES.text]


def test_the_same_job_recorded_in_two_languages_is_one_job() -> None:
    recorded_in_spanish = fact(
        FactKind.ACHIEVEMENT, **(ACME | {"title": "Ingeniera Backend Senior"})
    )

    found = jobs(
        line(Section.EXPERIENCE, LATENCY_ES.text, LATENCY, variants=[LATENCY_ES]),
        line(Section.EXPERIENCE, "Otro logro", recorded_in_spanish),
        facts=(LATENCY, recorded_in_spanish),
        language=Language.ES,
        variants=(LATENCY_ES,),
    )

    assert [job.title for job in found] == ["Ingeniera Backend Senior"]


@pytest.mark.parametrize(
    "changes", [{"approved_at": None}, {"language": Language.EN}], ids=["unapproved", "language"]
)
def test_other_localized_titles_are_ignored(changes: dict[str, object]) -> None:
    unusable = variant(LATENCY, "Reduje…", title="Directora de Ingeniería", **changes)

    (job,) = jobs(
        line(Section.EXPERIENCE, "Reduje…", LATENCY, variants=[unusable]),
        language=Language.ES,
        variants=(unusable,),
    )

    assert job.title == "Senior Backend Engineer"


def test_a_title_of_another_job_is_ignored() -> None:
    (job,) = jobs(
        line(Section.EXPERIENCE, "Mantuve…", CARRIERS, variants=[LATENCY_ES]),
        language=Language.ES,
        variants=VARIANTS_ES,
    )

    assert job.title == "Backend Developer"


def test_the_day_does_not_split_a_job() -> None:
    exact = fact(
        FactKind.ACHIEVEMENT,
        **(ACME | {"start_date": date(2022, 3, 15), "date_precision": DatePrecision.DAY}),
    )

    found = jobs(
        line(Section.EXPERIENCE, "One", LATENCY),
        line(Section.EXPERIENCE, "Two", exact),
        facts=(LATENCY, exact),
    )

    assert [len(job.items) for job in found] == [2]


def test_wrapped_text_becomes_one_line() -> None:
    (job,) = jobs(line(Section.EXPERIENCE, "Wrapped\n  over two lines", LATENCY))

    assert job.items[0].text == "Wrapped over two lines"


UNVERIFIED = fact(**ACME, verified_at=None)
OTHER_DEGREE = fact(FactKind.EDUCATION, title="MSc")
OTHER_PROJECT = fact(
    FactKind.PROJECT,
    title="Tide Clock",
    start_date=date(2023, 1, 1),
    date_precision=DatePrecision.YEAR,
)


@pytest.mark.parametrize(
    ("bad_line", "message"),
    [
        (line("variant", "A line", LATENCY), "unknown section 'variant'"),
        (line(Section.SUMMARY, "A line"), "cites no fact"),
        (line(Section.SUMMARY, "A line", fact(**ACME)), "not a verified fact"),
        (line(Section.SUMMARY, "A line", LATENCY, UNVERIFIED), "not a verified fact"),
        (line(Section.EXPERIENCE, "A line", DEGREE), "kind education cannot be in experience"),
        (line(Section.EXPERIENCE, "A line", LATENCY, CARRIERS), "different jobs"),
        (line(Section.EXPERIENCE, "A line", PROJECT), "kind project cannot be in experience"),
        (line(Section.PROJECTS, "A line", LATENCY), "kind achievement cannot be in projects"),
        (line(Section.PROJECTS, "A line", PROJECT, OTHER_PROJECT), "different projects"),
        (line(Section.EDUCATION, "A line", DEGREE, OTHER_DEGREE), "different dates"),
    ],
)
def test_a_line_that_cannot_be_placed_is_an_error(bad_line: DraftLine, message: str) -> None:
    with pytest.raises(RenderError, match=message):
        build_document(
            [bad_line], (*FACTS, UNVERIFIED, OTHER_DEGREE, OTHER_PROJECT), language=Language.EN
        )


def test_projects_keep_the_order_of_their_lines() -> None:
    (section,) = build_document(
        [
            line(Section.PROJECTS, "The most relevant", PROJECT),
            line(Section.PROJECTS, "The latest", OTHER_PROJECT),
            line(Section.PROJECTS, "More about the first", PROJECT),
        ],
        (PROJECT, OTHER_PROJECT),
        language=Language.EN,
    ).sections

    assert [(entry.title, entry.organization, entry.period) for entry in section.entries] == [
        ("Trail Alerts", None, "2016 – 2019"),  # noqa: RUF001
        ("Tide Clock", None, "2023 – Present"),  # noqa: RUF001
    ]
    assert [len(entry.items) for entry in section.entries] == [2, 1]


def test_returning_to_a_company_gives_two_jobs() -> None:
    returned = fact(
        FactKind.ACHIEVEMENT,
        **(LOGISTICS | {"start_date": date(2023, 1, 1), "end_date": date(2024, 1, 1)}),
        verified_at=NOW,
    )

    found = jobs(
        line(Section.EXPERIENCE, "First time", CARRIERS),
        line(Section.EXPERIENCE, "Second time", returned),
        facts=(CARRIERS, returned),
    )

    assert [job.period for job in found] == [
        "January 2023 – January 2024",  # noqa: RUF001
        "June 2019 – February 2022",  # noqa: RUF001
    ]


def test_a_cv_has_one_headline() -> None:
    headline = line(Section.HEADLINE, "Backend Engineer", LATENCY)

    with pytest.raises(RenderError, match="one headline"):
        build_document([headline, headline], FACTS, language=Language.EN)


def test_skills_are_grouped_and_keep_their_order_inside_each_group() -> None:
    skills = line(Section.SKILLS, "React, Python, Foo, PostgreSQL, TypeScript", LATENCY)

    (section,) = build_document([skills], FACTS, language=Language.EN).sections

    assert [(item.label, item.text) for item in section.items] == [
        ("Languages", "Python, TypeScript"),
        ("Frontend", "React"),
        ("Databases", "PostgreSQL"),
        ("Other", "Foo"),
    ]


def test_skills_without_any_group_stay_in_one_list() -> None:
    skills = line(Section.SKILLS, "Foo, Bar", LATENCY)

    (section,) = build_document([skills], FACTS, language=Language.EN).sections

    assert [(item.label, item.text) for item in section.items] == [(None, "Foo, Bar")]


def test_skill_groups_are_named_in_the_language_of_the_cv() -> None:
    skills = line(Section.SKILLS, "PostgreSQL, LangGraph", LATENCY)

    (section,) = build_document([skills], FACTS, language=Language.ES).sections

    assert [item.label for item in section.items] == ["Bases de datos", "IA"]
