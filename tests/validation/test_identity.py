# ruff: noqa: RUF001 (en dashes, as CVs write date ranges)
from datetime import date

import pytest
from fact_factories import make_fact, make_line, percentage

from copilot.domain import Fact, LineRule, Section, Technology
from copilot.validation.identity import check_identity

JOB = make_fact(
    summary="Rebuilt the billing service with the Payments team",
    technologies=(Technology(name="PostgreSQL"), Technology(name="Secrets Manager")),
    metrics=(percentage("40"),),
)
"""Backend Engineer at Acme Robotics, March 2022 to June 2024."""

CURRENT_JOB = make_fact(
    organization="Globex", title="Senior Backend Engineer", start_date=date(2024, 7, 1),
    end_date=None,
)  # fmt: skip
OLD_JOB = make_fact(
    organization="Initech", title="Developer", start_date=date(2019, 1, 1),
    end_date=date(2022, 2, 1),
)  # fmt: skip
DEGREE = make_fact(
    kind="education", organization="Example University", title="B.Sc. in Computer Science",
    start_date=date(2015, 1, 1), end_date=date(2019, 1, 1), date_precision="year",
    summary="Degree in computer science",
)  # fmt: skip
UNFINISHED_DEGREE = make_fact(
    kind="education", organization="Example University", title="M.Sc. in Data Science",
    start_date=date(2025, 1, 1), end_date=None, date_precision="year", summary="Part-time degree",
)  # fmt: skip
CERTIFICATE = make_fact(
    kind="certification", organization="Example Institute", title="Certified Cloud Practitioner",
    start_date=None, end_date=date(2023, 5, 1), expires_on=date(2026, 5, 1), summary="Certificate",
)  # fmt: skip


@pytest.mark.parametrize(
    ("text", "facts"),
    [
        ("Backend Engineer, Acme Robotics, Mar 2022 – Jun 2024", [JOB]),
        ("Acme Robotics — Backend Engineer (2022 – 2024)", [JOB]),
        ("Rebuilt Acme's billing service with the Payments team", [JOB]),
        ("Migrated PostgreSQL. Reduced costs by 40%", [JOB]),
        ("Lead a team that rotates keys with Secrets Manager", [JOB]),
        ("Designed, built and shipped the billing service", [JOB]),
        ("Languages: PostgreSQL", [JOB]),
        ("Senior Backend Engineer, Globex, July 2024 – Present", [CURRENT_JOB]),
        ("B.Sc. in Computer Science, Example University, 2015 – 2019", [DEGREE]),
        ("M.Sc. in Data Science (in progress), 2025", [UNFINISHED_DEGREE]),
        ("Certified Cloud Practitioner, Example Institute, May 2023", [CERTIFICATE]),
        ("Certified Cloud Practitioner, 2023 – 2026", [CERTIFICATE]),
        ("Certified Cloud Practitioner, valid until May 2026", [CERTIFICATE]),
    ],
)
def test_line_that_matches_its_facts_passes(text: str, facts: list[Fact]) -> None:
    assert check_identity(make_line(text, *facts), facts) is None


@pytest.mark.parametrize(
    ("text", "written"),
    [
        ("Rebuilt the billing service for Umbrella", "Umbrella"),
        ("Umbrella — Backend Engineer", "Umbrella"),
        ("Rebuilt the billing service on AWS", "AWS"),
        ("gRPC services for billing", "gRPC"),
        ("Kafka, PostgreSQL", "Kafka"),
        ("Kafka", "Kafka"),
    ],
)
def test_unknown_name_is_rejected(text: str, written: str) -> None:
    rejection = check_identity(make_line(text, JOB), [JOB])

    assert rejection is not None
    assert rejection.rule is LineRule.IDENTITY
    assert rejection.reason == f"names that are not in the cited facts: {written}"


@pytest.mark.parametrize(
    "text",
    [
        "Senior Backend Engineer, Acme Robotics",
        "Worked as a senior engineer at Acme Robotics",
        "Lead Backend Engineer, Acme Robotics",
        "Frontend Engineer, Acme Robotics",
        "Engineering Manager, Acme Robotics",
        "Backend Engineer Lead, Acme Robotics",
        "Architect, Acme Robotics",
        "Ingeniero de datos, Acme Robotics",
        "Master of Science, 2022",
    ],
)
def test_other_title_is_rejected(text: str) -> None:
    rejection = check_identity(make_line(text, JOB), [JOB])

    assert rejection is not None
    assert "is not a title of the cited facts" in rejection.reason


def test_seniority_cannot_be_dropped() -> None:
    assert check_identity(make_line("Backend Engineer, Globex", CURRENT_JOB), [CURRENT_JOB])


@pytest.mark.parametrize(
    ("text", "facts"),
    [
        ("Backend Engineer, 2021 – 2024", [JOB]),
        ("Backend Engineer, April 2022 – June 2024", [JOB]),
        ("Backend Engineer, 5 March 2022 – June 2024", [JOB]),
        ("Backend Engineer, 2022 – Present", [JOB]),
        ("Backend Engineer, 2024 – 2022", [JOB]),
        ("Rebuilt the billing service in 2023", [JOB]),
        ("Served 2000 users", [JOB]),
        ("B.Sc. in Computer Science, January 2019", [DEGREE]),
        ("Certified Cloud Practitioner, May 2026", [CERTIFICATE]),
    ],
)
def test_date_that_the_facts_do_not_show_is_rejected(text: str, facts: list[Fact]) -> None:
    rejection = check_identity(make_line(text, *facts), facts)

    assert rejection is not None
    assert "does not match the dates" in rejection.reason


def test_range_cannot_join_two_jobs() -> None:
    line = make_line("Building backends, 2019 – 2024", OLD_JOB, JOB)

    assert check_identity(line, [OLD_JOB, JOB]) is not None


def test_range_can_join_facts_of_the_same_job() -> None:
    first = make_fact(start_date=date(2020, 1, 1), end_date=date(2021, 5, 1))
    line = make_line("Backend Engineer, January 2020 – June 2024", first, JOB)

    assert check_identity(line, [first, JOB]) is None


def test_unfinished_degree_cannot_read_as_completed() -> None:
    line = make_line("M.Sc. in Data Science, Example University, 2025", UNFINISHED_DEGREE)

    rejection = check_identity(line, [UNFINISHED_DEGREE])

    assert rejection is not None
    assert "in progress" in rejection.reason


def test_localized_title_is_accepted_only_when_given() -> None:
    line = make_line("Ingeniero Backend, Acme Robotics", JOB)

    assert check_identity(line, [JOB], [(JOB, "Ingeniero Backend")]) is None
    assert check_identity(line, [JOB]) is not None


@pytest.mark.parametrize(
    ("text", "passes"),
    [
        ("Engineer with experience in PostgreSQL", True),
        ("Ingeniero de software con experiencia en PostgreSQL", True),
        ("Ingeniera backend en Acme Robotics", True),
        ("Senior engineer with experience in PostgreSQL", False),
        ("Director of Engineering at Acme Robotics", False),
        ("Works with PostgreSQL as Director", False),
    ],
)
def test_a_summary_can_open_with_a_position_in_lower_case(text: str, passes: bool) -> None:
    summary = make_line(text, OLD_JOB, JOB).model_copy(update={"section": Section.SUMMARY})

    assert (check_identity(summary, [OLD_JOB, JOB]) is None) is passes


def test_only_a_summary_describes_the_person() -> None:
    assert check_identity(make_line("Architect of the billing service", JOB), [JOB]) is not None


FULL_STACK_JOB = make_fact(
    organization="Acme Robotics",
    title="Senior Full Stack Developer",
    summary="Led the payments team and its React screens",
    technologies=(Technology(name="React"), Technology(name="AWS Secrets Manager")),
)


@pytest.mark.parametrize(
    ("text", "passes"),
    [
        # What somebody does, whatever their jobs were called.
        ("Software Engineer", True),
        ("Backend Engineer", True),
        ("Full-Stack Developer", True),
        ("Backend and Cloud Engineer", True),
        ("Ingeniero de Software", True),
        ("Software Engineer | React", True),
        ("Senior Full Stack Developer", True),  # an exact title of the fact
        ("Full Stack Engineer, Payments", True),
        # A level or another position only as part of an exact title.
        ("Senior Software Engineer", False),
        ("Senior | Backend Engineer", False),
        ("Lead Developer", False),
        ("Engineering Manager", False),
        ("Software Architect", False),
        # An employer or a technology that the facts do not show, also as the first word.
        ("Globex Engineer", False),
        ("Globex | Backend Engineer", False),
        ("Kubernetes Engineer", False),
        ("Backend Engineer at Initech", False),
    ],
)
def test_a_headline_names_the_work_and_not_a_job(text: str, passes: bool) -> None:
    headline = make_line(text, FULL_STACK_JOB).model_copy(update={"section": Section.HEADLINE})

    assert (check_identity(headline, [FULL_STACK_JOB]) is None) is passes
