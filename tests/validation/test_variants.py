from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from fact_factories import make_fact

from copilot.domain import (
    Angle,
    DraftLine,
    Fact,
    FactVariant,
    Language,
    LineRule,
    Role,
    RoleText,
    Section,
    Technology,
)
from copilot.validation import validate_cv_line
from copilot.validation.variants import check_variants

FACT = make_fact(
    summary="Contributed to the hybrid search of the billing service",
    technologies=(Technology(name="PostgreSQL", aliases=("Postgres",)), Technology(name="Go")),
)


def make_variant(**changes: Any) -> FactVariant:
    values: dict[str, Any] = {
        "id": uuid4(),
        "fact_id": FACT.id,
        "language": Language.EN,
        "angle": Angle.ANY,
        "text": "Contributed the hybrid search of the billing service, using PostgreSQL.",
        "approved_at": datetime(2026, 1, 1, tzinfo=UTC),
    }
    return FactVariant(**values | changes)


VARIANT = make_variant()


def make_line(text: str, *variants: FactVariant, **changes: Any) -> DraftLine:
    values: dict[str, Any] = {
        "section": Section.EXPERIENCE,
        "text": text,
        "fact_ids": (FACT.id,),
        "variant_ids": tuple(variant.id for variant in variants),
    }
    return DraftLine(**values | changes)


def reason(
    line: DraftLine, *variants: FactVariant, facts: tuple[Fact, ...] = (FACT,)
) -> str | None:
    rejection = check_variants(line, facts, variants, language=Language.EN)
    assert rejection is None or rejection.rule is LineRule.VARIANT_REFERENCE
    return rejection.reason if rejection else None


@pytest.mark.parametrize(
    "text",
    [
        VARIANT.text,
        "Contributed the hybrid search of the billing service",
        "Using PostgreSQL, contributed the hybrid search of a billing service.",
    ],
    ids=["unchanged", "shorter", "reordered, with another article"],
)
def test_approved_words_can_be_cut_and_reordered(text: str) -> None:
    assert reason(make_line(text, VARIANT), VARIANT) is None


@pytest.mark.parametrize(
    ("text", "added"),
    [
        ("Led the hybrid search of the billing service", "Led"),
        ("Contributed the scalable hybrid search", "scalable"),
        ("Contributed the hybrid search of two services", "two, services"),
        ("Never contributed the hybrid search", "Never"),
    ],
    ids=["stronger verb", "adjective", "quantity", "negation"],
)
def test_any_other_word_is_rejected(text: str, added: str) -> None:
    assert reason(make_line(text, VARIANT), VARIANT) == (
        f"words that the approved text does not have: {added}"
    )


def test_words_of_a_variant_that_is_not_cited_do_not_count() -> None:
    other = make_variant(text="Led the billing service")

    assert "Led" in (reason(make_line("Led the billing service", VARIANT), VARIANT, other) or "")


def test_cited_variants_have_to_be_usable() -> None:
    pending = make_variant(approved_at=None)
    spanish = make_variant(language=Language.ES)
    foreign = make_variant(fact_id=uuid4())

    assert reason(make_line("Contributed")) == "the line cites no variant"
    assert "do not exist" in (reason(make_line("Contributed", VARIANT)) or "")
    assert "not approved" in (reason(make_line("Contributed", pending), pending) or "")
    assert "not written in 'en'" in (reason(make_line("Contributed", spanish), spanish) or "")
    assert "do not belong" in (reason(make_line("Contributed", foreign), foreign) or "")


def test_every_cited_fact_needs_its_own_variant() -> None:
    other = make_fact()
    line = make_line("Contributed", VARIANT, fact_ids=(FACT.id, other.id))

    assert "do not belong" in (reason(line, VARIANT, facts=(FACT, other)) or "")


def test_skills_only_list_technologies_of_their_facts() -> None:
    assert reason(make_line("Postgres, Go", section=Section.SKILLS)) is None
    assert "Expert, in" in (reason(make_line("Expert in Go", section=Section.SKILLS)) or "")
    assert "Rust" in (reason(make_line("Go, Rust", section=Section.SKILLS)) or "")


def test_all_the_rules_run_together() -> None:
    line = make_line("Led 40% of the hybrid search", VARIANT)

    rejections = validate_cv_line(
        line, [FACT], known_technologies=(), variants=[VARIANT], language=Language.EN
    )

    assert [r.rule for r in rejections] == [LineRule.NUMBERS, LineRule.VARIANT_REFERENCE]


def test_line_without_facts_gets_only_that_reason() -> None:
    line = make_line("Contributed", VARIANT, fact_ids=())

    rejections = validate_cv_line(
        line, [FACT], known_technologies=(), variants=[VARIANT], language=Language.EN
    )

    assert [r.rule for r in rejections] == [LineRule.FACT_REFERENCE]


SUMMARY = RoleText(
    section=Section.SUMMARY,
    id=uuid4(),
    role=Role.BACKEND,
    language=Language.EN,
    text="Senior Billing Engineer with experience in Postgres.",
    fact_ids=(FACT.id,),
    approved_at=datetime(2026, 1, 1, tzinfo=UTC),
)


def check_opening(
    summary: RoleText | None, text: str = SUMMARY.text, *facts: Fact, language: Language
) -> tuple[LineRule, ...]:
    facts = facts or (FACT,)
    line = make_line(text, section=Section.SUMMARY, fact_ids=tuple(fact.id for fact in facts))
    title = make_variant(title="Senior Billing Engineer", language=Language.EN)
    rejections = validate_cv_line(
        line,
        [FACT, OTHER],
        known_technologies=[],
        variants=[title],
        language=language,
        role_text=summary,
    )
    return tuple(rejection.rule for rejection in rejections)


OTHER = make_fact(technologies=(Technology(name="PostgreSQL", aliases=("Postgres",)),))


def test_only_the_approved_summary_passes_word_for_word() -> None:
    assert check_opening(SUMMARY, language=Language.EN) == ()

    rule = (LineRule.VARIANT_REFERENCE,)
    pending = SUMMARY.model_copy(update={"approved_at": None})
    shorter = "Senior Billing Engineer."
    assert check_opening(None, language=Language.EN) == rule
    assert check_opening(pending, language=Language.EN) == rule
    assert check_opening(SUMMARY, shorter, language=Language.EN) == rule
    assert check_opening(SUMMARY, SUMMARY.text, FACT, OTHER, language=Language.EN) == rule


def test_a_summary_uses_neither_the_text_nor_the_titles_of_another_language() -> None:
    rules = check_opening(SUMMARY, language=Language.ES)

    assert rules == (LineRule.IDENTITY, LineRule.VARIANT_REFERENCE)


def test_a_headline_is_the_approved_one_and_not_the_summary() -> None:
    headline = SUMMARY.model_copy(update={"section": Section.HEADLINE, "text": "Backend Engineer"})
    line = make_line(headline.text, section=Section.HEADLINE, variant_ids=())

    def rules(role_text: RoleText | None, text: str = headline.text) -> tuple[LineRule, ...]:
        rejections = validate_cv_line(
            line.model_copy(update={"text": text}),
            [FACT],
            known_technologies=[],
            variants=[],
            language=Language.EN,
            role_text=role_text,
        )
        return tuple(rejection.rule for rejection in rejections)

    assert rules(headline) == ()
    rejected = (LineRule.VARIANT_REFERENCE,)
    assert rules(headline, "Software Engineer") == rejected
    assert rules(None) == rejected
    assert rules(headline.model_copy(update={"section": Section.SUMMARY})) == rejected
