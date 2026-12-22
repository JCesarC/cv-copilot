"""Rule 1, and how the rules work together.

`check_numbers` is an exercise with tests of its own, so here it is replaced by a stub.
"""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from fact_factories import make_fact, make_line

from copilot.domain import DraftLine, FactVariant, FactVariantInput, LineRule, Rejection, Technology
from copilot.validation import check_variant, lines, validate_line

KAFKA = Technology(name="Kafka")


@pytest.fixture(autouse=True)
def numbers_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lines, "check_numbers", lambda line, facts: None)


def rules(rejections: tuple[Rejection, ...]) -> list[LineRule]:
    return [rejection.rule for rejection in rejections]


def test_line_with_verified_facts_passes() -> None:
    fact = make_fact()

    assert validate_line(make_line(fact.summary, fact), [fact], known_technologies=()) == ()


def test_line_without_facts_is_rejected() -> None:
    line = DraftLine(section="Experience", text="Rebuilt the billing service", fact_ids=())

    assert rules(validate_line(line, [make_fact()], known_technologies=())) == ["fact_reference"]


def test_one_valid_fact_does_not_cover_for_a_bad_one() -> None:
    fact, unverified, unknown = make_fact(), make_fact(verified_at=None), make_fact(id=uuid4())

    for bad in (unverified, unknown):
        line = make_line(fact.summary, fact, bad)
        (rejection,) = validate_line(line, [fact, unverified], known_technologies=())

        assert rejection.rule is LineRule.FACT_REFERENCE
        assert str(bad.id) in rejection.reason
        assert str(fact.id) not in rejection.reason


def test_every_broken_rule_is_reported() -> None:
    fact = make_fact()
    line = make_line("Rebuilt the billing service with kafka in 2021", fact)

    rejections = validate_line(line, [fact], known_technologies=[KAFKA])

    assert rules(rejections) == ["technologies", "identity"]


def test_fact_that_is_not_cited_does_not_support_the_line() -> None:
    cited, other = make_fact(), make_fact(organization="Globex", technologies=(KAFKA,))
    line = make_line("Rebuilt the billing service with Kafka at Globex", cited)

    rejections = validate_line(line, [cited, other], known_technologies=[KAFKA])

    assert rules(rejections) == ["technologies", "identity"]


@pytest.mark.parametrize("approved", [True, False])
def test_localized_title_needs_an_approved_variant(approved: bool) -> None:
    fact = make_fact()
    variant = FactVariant.model_validate(
        {
            "id": uuid4(),
            "fact_id": fact.id,
            "language": "es",
            "angle": "any",
            "title": "Ingeniero Backend",
            "text": "Reconstruí el servicio de cobros",
            "approved_at": datetime(2026, 1, 1, tzinfo=UTC) if approved else None,
        }
    )
    line = make_line("Ingeniero Backend, Acme Robotics", fact)

    rejections = validate_line(line, [fact], known_technologies=(), variants=[variant])

    assert (rejections == ()) is approved


def test_variant_is_checked_before_approval() -> None:
    fact = make_fact(start_date=date(2022, 3, 1))
    good = FactVariantInput.model_validate(
        {
            "language": "es",
            "angle": "any",
            "title": "Ingeniero Backend",
            "text": "Reconstruí el servicio de cobros en Acme Robotics",
        }
    )
    bad = good.model_copy(update={"text": "Reconstruí el servicio de cobros con kafka en 2020"})

    assert check_variant(good, fact, known_technologies=[KAFKA]) == ()
    assert rules(check_variant(bad, fact, known_technologies=[KAFKA])) == [
        "technologies",
        "identity",
    ]
