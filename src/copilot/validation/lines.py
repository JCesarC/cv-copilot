"""Run the deterministic rules on a CV line, or on a text before its approval."""

from collections.abc import Iterable, Sequence
from uuid import UUID

from copilot.domain import (
    DraftLine,
    Fact,
    FactInput,
    FactVariant,
    FactVariantInput,
    Language,
    LineRule,
    Rejection,
    RoleText,
    RoleTextInput,
    Section,
    Technology,
)
from copilot.validation.identity import LocalizedTitle, check_identity
from copilot.validation.numbers import check_numbers
from copilot.validation.technologies import check_technologies
from copilot.validation.variants import check_variants


def validate_cv_line(
    line: DraftLine,
    facts: Sequence[Fact],
    *,
    known_technologies: Iterable[Technology],
    variants: Sequence[FactVariant],
    language: Language,
    role_text: RoleText | None = None,
) -> tuple[Rejection, ...]:
    """Apply every deterministic rule to a line of a CV in `language`: rules 1 to 4, and 7.

    A headline and a summary need `role_text`: the one that the maintainer approved for that section
    of this CV, the only one it can show.
    """
    if line.section in (Section.HEADLINE, Section.SUMMARY):
        # It cites no variant, so its titles can be the ones of any variant of its facts.
        cited = [variant for variant in variants if variant.language is language]
    else:
        cited = [variant for variant in variants if variant.id in line.variant_ids]
    rejections = validate_line(line, facts, known_technologies=known_technologies, variants=cited)
    if any(rejection.rule is LineRule.FACT_REFERENCE for rejection in rejections):
        return rejections  # Without its facts, their variants say nothing either.
    unapproved = check_variants(line, facts, variants, language=language, role_text=role_text)
    return (*rejections, unapproved) if unapproved else rejections


def validate_line(
    line: DraftLine,
    facts: Iterable[Fact],
    *,
    known_technologies: Iterable[Technology],
    variants: Iterable[FactVariant] = (),
) -> tuple[Rejection, ...]:
    """Apply rules 1 to 4. An empty result means that the line passes them.

    `facts` can hold more facts than the line cites, but only the cited ones support it. `variants`
    are used for their localized titles, and only if they are approved. All the rejections are
    returned, so that one retry can fix them together.
    """
    by_id = {fact.id: fact for fact in facts}
    if rejection := _check_references(line, by_id):
        return (rejection,)  # Without its facts there is nothing to compare the line with.
    cited = [by_id[fact_id] for fact_id in dict.fromkeys(line.fact_ids)]
    localized_titles = [
        (by_id[variant.fact_id], variant.title)
        for variant in variants
        if variant.title and variant.approved_at and variant.fact_id in line.fact_ids
    ]
    return _check_claims(line, cited, known_technologies, localized_titles)


def check_variant(
    variant: FactVariantInput, fact: FactInput, *, known_technologies: Iterable[Technology]
) -> tuple[Rejection, ...]:
    """Apply rules 2 to 4 to a variant submitted for approval.

    Its localized title counts as a valid title: a translation cannot be compared word by word, and
    the maintainer reads it before approving. Its numbers and technologies are checked all the same.
    """
    text = f"{variant.title}\n{variant.text}" if variant.title else variant.text
    line = DraftLine(section="variant", text=text, fact_ids=())
    localized_titles = [(fact, variant.title)] if variant.title else []
    return _check_claims(line, [fact], known_technologies, localized_titles)


def check_role_text(
    role_text: RoleTextInput,
    facts: Sequence[Fact],
    *,
    known_technologies: Iterable[Technology],
    variants: Iterable[FactVariant] = (),
) -> tuple[Rejection, ...]:
    """Apply rules 1 to 4 to a headline or summary submitted for approval."""
    line = DraftLine(section=role_text.section, text=role_text.text, fact_ids=role_text.fact_ids)
    return validate_line(
        line,
        facts,
        known_technologies=known_technologies,
        variants=[variant for variant in variants if variant.language is role_text.language],
    )


def _check_references(line: DraftLine, facts: dict[UUID, Fact]) -> Rejection | None:
    """Rule 1. Every cited fact must be usable: one good ID does not cover for a made-up one."""
    if not line.fact_ids:
        reason = "the line cites no fact"
    elif missing := [str(fact_id) for fact_id in line.fact_ids if fact_id not in facts]:
        reason = f"cited facts that do not exist: {', '.join(missing)}"
    elif pending := [str(id_) for id_ in line.fact_ids if facts[id_].verified_at is None]:
        reason = f"cited facts that are not verified: {', '.join(pending)}"
    else:
        return None
    return Rejection(rule=LineRule.FACT_REFERENCE, reason=reason)


def _check_claims(
    line: DraftLine,
    facts: Sequence[FactInput],
    known_technologies: Iterable[Technology],
    localized_titles: Sequence[LocalizedTitle],
) -> tuple[Rejection, ...]:
    results = (
        check_numbers(line, facts),
        check_technologies(line, facts, known_technologies),
        check_identity(line, facts, localized_titles),
    )
    return tuple(rejection for rejection in results if rejection is not None)
