from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from copilot.domain import DraftLine, Evidence, FactInput, Metric


@pytest.mark.parametrize(
    "values",
    [
        {"kind": "percentage", "value": 40, "label": "latency reduction"},
        {"kind": "amount", "value": "1200.50", "unit": "USD", "label": "monthly savings"},
        {"kind": "duration", "value": 200, "unit": "millisecond", "label": "p95 latency"},
        {"kind": "count", "value": 12, "unit": "services", "label": "services migrated"},
        {"kind": "count", "value": 3, "label": "team size"},
    ],
    ids=lambda values: values["kind"],
)
def test_metric_accepts_the_unit_of_its_kind(values: dict[str, Any]) -> None:
    assert Metric(**values).value == Decimal(values["value"])


@pytest.mark.parametrize(
    "values",
    [
        {"kind": "percentage", "value": 40, "unit": "%"},
        {"kind": "amount", "value": 1200},
        {"kind": "amount", "value": 1200, "unit": "dollars"},
        {"kind": "duration", "value": 200},
        {"kind": "duration", "value": 200, "unit": "ms"},
        {"kind": "count", "value": -1},
    ],
)
def test_metric_rejects_an_ambiguous_value(values: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Metric(**values, label="something")


def test_metric_keeps_decimals_exact_when_the_import_file_has_a_float() -> None:
    metric = Metric.model_validate_json('{"kind": "percentage", "value": 99.9, "label": "uptime"}')

    assert metric.value == Decimal("99.9")


@pytest.mark.parametrize("kind", ["link", "repository"])
def test_evidence_needs_a_url_unless_it_is_a_document(kind: str) -> None:
    Evidence.model_validate({"kind": kind, "reference": "https://example.com/project"})
    Evidence.model_validate({"kind": "document", "reference": "Reference letter, 2024"})

    with pytest.raises(ValidationError):
        Evidence.model_validate({"kind": kind, "reference": "the project repository"})


def test_fact_file_with_a_misspelled_field_is_rejected() -> None:
    record = {
        "kind": "responsibility",
        "language": "en",
        "start_date": "2022-03-01",
        "date_precision": "month",
        "summary": "Maintained the billing service",
    }
    assert FactInput.model_validate(record).start_date == date(2022, 3, 1)

    with pytest.raises(ValidationError, match="organisation"):
        FactInput.model_validate(record | {"organisation": "Acme Robotics"})


def test_draft_line_without_facts_reaches_the_validator() -> None:
    assert DraftLine(section="Experience", text="A line", fact_ids=()).fact_ids == ()
