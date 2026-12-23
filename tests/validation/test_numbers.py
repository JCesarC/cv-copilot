"""Rule 2: numbers."""

import pytest
from fact_factories import amount, count, duration, make_fact, make_line, percentage

from copilot.domain import LineRule, Metric, Technology
from copilot.validation.numbers import check_numbers


@pytest.mark.parametrize(
    ("text", "metric"),
    [
        ("Cut p95 latency by 40%", percentage("40")),
        ("Cut p95 latency by 40 %", percentage("40.0")),
        ("Kept uptime at 99.9%", percentage("99.9")),
        ("Served 1,200 users", count("1200")),
        ("Served 1200 users", count("1200")),
        ("Handled 10k requests", count("10000")),
        ("Brought p95 latency down to 200 ms", duration("200", "millisecond")),
        ("Brought p95 latency down to 200ms", duration("200", "millisecond")),
        ("Reduje el despliegue a 8 minutos", duration("8", "minute")),
        ("Saved $1,200 per month", amount("1200", "USD")),
        ("Saved $1.2M", amount("1200000", "USD")),
        ("Saved $1.2 million", amount("1200000", "USD")),
        ("Saved 1,200 USD", amount("1200", "USD")),
        ("Saved $1,200 MXN", amount("1200", "MXN")),
        ("Cut p95 latency by 40 percent", percentage("40")),
        ("Redujo la latencia 40 por ciento", percentage("40")),
        ("Led a 5-year migration", duration("5", "year")),
        ("Reached 400 thousand users.", count("400000")),
        ("Made the build 3x faster", count("3", "x")),
        ("Stored 200MB per robot", count("200", "MB")),
    ],
)
def test_number_that_matches_a_metric_passes(text: str, metric: Metric) -> None:
    fact = make_fact(metrics=(metric,))

    assert check_numbers(make_line(text, fact), [fact]) is None


@pytest.mark.parametrize(
    ("text", "number", "metric"),
    [
        ("Cut p95 latency by 45%", "45", percentage("40")),
        ("Kept uptime at 99.99%", "99.99", percentage("99.9")),
        ("Made the build 3x faster", "3", percentage("40")),
        ("Migrated 40 services", "40", percentage("40")),
        ("Cut p95 latency by 40%", "40", count("40")),
        ("Brought p95 latency down to 200 s", "200", duration("200", "millisecond")),
        ("Saved €1,200 per month", "1,200", amount("1200", "USD")),
        ("Saved $1,200 per month", "1,200", amount("1200", "MXN")),
        ("Reached 400 thousand users", "400 thousand", count("400")),
        ("Reached 10M users", "10M", count("10")),
        ("Made the build 3x faster", "3x", count("3", "people")),
        ("Made the build 3 times faster", "3 times", count("3", "people")),
        ("Stored 200MB per robot", "200MB", count("200")),
        ("Cut costs by ½", "½", percentage("50")),
        ("Cut costs by .5%", ".5%", percentage("5")),
        ("Reached 1,20,0 users", "1,20,0", count("1200")),
        ("Supported the team 24/7", "24", count("7")),
    ],
)
def test_number_without_a_matching_metric_is_rejected(
    text: str, number: str, metric: Metric
) -> None:
    fact = make_fact(metrics=(metric,))

    rejection = check_numbers(make_line(text, fact), [fact])

    assert rejection is not None
    assert rejection.rule is LineRule.NUMBERS
    assert number in rejection.reason


def test_every_unsupported_number_is_reported_and_no_other() -> None:
    fact = make_fact(metrics=(duration("800", "millisecond"),))
    line = make_line("Cut latency from 800 ms to 150 ms across 12 services", fact)

    rejection = check_numbers(line, [fact])

    assert rejection is not None
    assert "150" in rejection.reason
    assert "12" in rejection.reason
    assert "800" not in rejection.reason


def test_metrics_of_any_cited_fact_count() -> None:
    latency = make_fact(metrics=(percentage("40"),))
    users = make_fact(metrics=(count("1200"),))
    line = make_line("Cut latency by 40% for 1,200 users", latency, users)

    assert check_numbers(line, [latency, users]) is None


@pytest.mark.parametrize(
    "text",
    [
        "Moved the invoices to S3 and the workers to EC2",
        "Backend Engineer, March 2022 – June 2024",  # noqa: RUF001
        "Rebuilt the billing service",
    ],
)
def test_names_and_dates_are_not_numbers(text: str) -> None:
    fact = make_fact()

    assert check_numbers(make_line(text, fact), [fact]) is None


def test_two_numbers_can_share_a_unit() -> None:
    fact = make_fact(metrics=(duration("25", "minute"), duration("8", "minute")))

    assert check_numbers(make_line("Cut CI time from 25 to 8 minutes", fact), [fact]) is None


def test_digits_in_a_cited_name_are_not_numbers() -> None:
    fact = make_fact(organization="3M", technologies=(Technology(name="HTTP/2"),))

    assert check_numbers(make_line("Moved the 3M gateway to HTTP/2", fact), [fact]) is None
