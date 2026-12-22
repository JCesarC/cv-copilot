"""Rule 2. These tests define the exercise: most fail until `check_numbers` is implemented."""

import pytest
from fact_factories import amount, count, duration, make_fact, make_line, percentage

from copilot.domain import LineRule, Metric
from copilot.validation.numbers import check_numbers, text_to_scan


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


@pytest.mark.parametrize(
    ("text", "scanned"),
    [
        ("Cut CI time from 25 to 8 minutes", "Cut CI time from 25 minutes to 8 minutes"),
        ("Saved 30-40%", "Saved 30 %-40%"),
        ("Moved 9 services in 8 weeks", "Moved 9 services in 8 weeks"),
        ("Built at 3M since March 2022", "Built at    since           "),
    ],
)
def test_text_to_scan_is_already_given(text: str, scanned: str) -> None:
    """Part of the starting point, not of the exercise."""
    fact = make_fact(organization="3M")

    assert text_to_scan(make_line(text, fact), [fact]) == scanned
