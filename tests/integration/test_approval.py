from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.domain import (
    Angle,
    Fact,
    FactInput,
    FactKind,
    FactSource,
    FactVariantInput,
    Language,
    LineRule,
    Rejection,
    Technology,
)
from copilot.facts.approval import ApprovalError, VariantRejectedError, approve_variant

pytestmark = pytest.mark.integration

FIRST, LATER = datetime(2026, 1, 15, tzinfo=UTC), datetime(2026, 2, 1, tzinfo=UTC)


def passes(
    variant: FactVariantInput, fact: FactInput, *, known_technologies: Sequence[Technology]
) -> tuple[Rejection, ...]:
    assert [technology.name for technology in known_technologies] == ["Postgres"]
    return ()


def fails(
    variant: FactVariantInput, fact: FactInput, *, known_technologies: Sequence[Technology]
) -> tuple[Rejection, ...]:
    return (Rejection(rule=LineRule.NUMBERS, reason="45% is not in the fact"),)


def yes(variant: FactVariantInput, fact: Fact) -> bool:
    return True


@pytest.fixture
def variants(session: Session) -> list[models.FactVariant]:
    """The English and Spanish variants of one verified fact."""
    variants = [
        models.FactVariant(language=language, angle=Angle.ANY, text="Text") for language in Language
    ]
    fact = models.Fact(
        kind=FactKind.SPOKEN_LANGUAGE,
        language=Language.EN,
        title="English",
        summary="Professional working proficiency",
        source=FactSource.IMPORT,
        verified_at=FIRST,
        technologies=[models.Technology(name="Postgres")],
        variants=variants,
    )
    session.add(fact)
    session.flush()
    return variants


def test_approval_covers_one_language(session: Session, variants: list[models.FactVariant]) -> None:
    english, spanish = variants

    assert approve_variant(session, english.id, check=passes, confirm=yes, now=LATER)

    assert english.approved_at == LATER
    assert spanish.approved_at is None


def test_variant_that_breaks_a_rule_never_reaches_the_maintainer(
    session: Session, variants: list[models.FactVariant]
) -> None:
    def unreachable(variant: FactVariantInput, fact: Fact) -> bool:
        raise AssertionError("asked about a rejected variant")

    with pytest.raises(VariantRejectedError, match="numbers: 45% is not in the fact"):
        approve_variant(session, variants[0].id, check=fails, confirm=unreachable, now=LATER)

    assert variants[0].approved_at is None


def test_maintainer_can_say_no(session: Session, variants: list[models.FactVariant]) -> None:
    approved = approve_variant(
        session, variants[0].id, check=passes, confirm=lambda variant, fact: False, now=LATER
    )

    assert not approved
    assert variants[0].approved_at is None


def test_unusable_variant_cannot_be_approved(
    session: Session, variants: list[models.FactVariant]
) -> None:
    english, spanish = variants
    english.approved_at = FIRST
    with pytest.raises(ApprovalError, match="already approved"):
        approve_variant(session, english.id, check=passes, confirm=yes, now=LATER)
    with pytest.raises(ApprovalError, match="there is no variant"):
        approve_variant(session, uuid4(), check=passes, confirm=yes, now=LATER)
    spanish.fact.verified_at = None
    with pytest.raises(ApprovalError, match="not verified"):
        approve_variant(session, spanish.id, check=passes, confirm=yes, now=LATER)
