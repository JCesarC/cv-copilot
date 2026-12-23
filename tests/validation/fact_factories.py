"""Facts for the validator tests. Everything here is fictional."""

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from copilot.domain import DraftLine, Fact, Metric


def make_fact(**changes: Any) -> Fact:
    """A verified job fact at Acme Robotics, from March 2022 to June 2024, without metrics."""
    values: dict[str, Any] = {
        "id": uuid4(),
        "kind": "achievement",
        "language": "en",
        "organization": "Acme Robotics",
        "title": "Backend Engineer",
        "start_date": date(2022, 3, 1),
        "end_date": date(2024, 6, 1),
        "date_precision": "month",
        "summary": "Rebuilt the billing service",
        "source": "import",
        "verified_at": datetime(2026, 1, 1, tzinfo=UTC),
    }
    return Fact(**values | changes)


def make_line(text: str, *facts: Fact) -> DraftLine:
    return DraftLine(section="Experience", text=text, fact_ids=tuple(fact.id for fact in facts))


def percentage(value: str) -> Metric:
    return Metric.model_validate({"kind": "percentage", "value": value, "label": "test metric"})


def count(value: str, unit: str | None = None) -> Metric:
    return Metric.model_validate(
        {"kind": "count", "value": value, "unit": unit, "label": "test metric"}
    )


def amount(value: str, currency: str) -> Metric:
    return Metric.model_validate(
        {"kind": "amount", "value": value, "unit": currency, "label": "test metric"}
    )


def duration(value: str, unit: str) -> Metric:
    return Metric.model_validate(
        {"kind": "duration", "value": value, "unit": unit, "label": "test metric"}
    )
