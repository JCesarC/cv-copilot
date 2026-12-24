"""Rule 7: a line only says what an approved text already says (docs/spec.md, section 7).

A draft may shorten or reorder the approved variants it cites. That can be checked without a model:
every word of the line must be in them, except for a few words that only join others. What a draft
changes by leaving words out, or by moving them, is for the judge (rule 5).
"""

import re
from collections.abc import Iterable

from copilot.domain import (
    DraftLine,
    Fact,
    FactVariant,
    Language,
    LineRule,
    Rejection,
    RoleText,
    Section,
)
from copilot.validation.names import blank, find_names, technology_names

_WORD = re.compile(r"\w+")

# They join the pieces of a text that was cut or reordered. No negations, no quantities and nothing
# that says who did the work.
_CONNECTORS = frozenset(
    {
        *("a", "an", "and", "the", "of", "in", "on", "at", "to", "for", "from", "by", "with"),
        *("using", "that", "which"),
        *("un", "una", "el", "la", "los", "las", "y", "e", "de", "del", "al", "en", "con", "por"),
        *("para", "que", "mediante"),
    }
)


def check_variants(
    line: DraftLine,
    facts: Iterable[Fact],
    variants: Iterable[FactVariant],
    *,
    language: Language,
    role_text: RoleText | None = None,
) -> Rejection | None:
    """Reject the line unless approved variants of its facts, in `language`, contain its words.

    The skills, the headline and the summary cite no variant, so they have their own versions of the
    rule.
    """
    if line.section == Section.SKILLS:
        problem = _more_than_names(line, facts)
    elif line.section in (Section.HEADLINE, Section.SUMMARY):
        problem = _not_the_approved_text(line, role_text, language)
    else:
        problem = _unusable_variants(line, variants, language) or _added_words(line, variants)
    return Rejection(rule=LineRule.VARIANT_REFERENCE, reason=problem) if problem else None


def _more_than_names(line: DraftLine, facts: Iterable[Fact]) -> str | None:
    """Skills are names, which need no approved phrasing as long as nothing is said about them."""
    cited = [fact for fact in facts if fact.id in line.fact_ids]
    names = technology_names(technology for fact in cited for technology in fact.technologies)
    rest = _WORD.findall(blank(line.text, find_names(line.text, names)))
    if not rest:
        return None
    return f"a skills line can only list technologies of the cited facts, not: {', '.join(rest)}"


def _not_the_approved_text(
    line: DraftLine, approved: RoleText | None, language: Language
) -> str | None:
    if approved is None or approved.approved_at is None or approved.section != line.section:
        return f"there is no approved {line.section} for this CV"
    if approved.language is not language:
        return f"the approved {line.section} is not written in '{language}'"
    if line.text != approved.text or set(line.fact_ids) != set(approved.fact_ids):
        return f"a {line.section} can only be the approved one, word for word and with its facts"
    return None


def _unusable_variants(
    line: DraftLine, variants: Iterable[FactVariant], language: Language
) -> str | None:
    by_id = {variant.id: variant for variant in variants}
    if not line.variant_ids:
        return "the line cites no variant"
    if missing := [str(id_) for id_ in line.variant_ids if id_ not in by_id]:
        return f"cited variants that do not exist: {', '.join(missing)}"
    cited = [by_id[id_] for id_ in line.variant_ids]
    if pending := [str(variant.id) for variant in cited if variant.approved_at is None]:
        return f"cited variants that are not approved: {', '.join(pending)}"
    if foreign := [str(variant.id) for variant in cited if variant.language is not language]:
        return f"cited variants that are not written in '{language}': {', '.join(foreign)}"
    if {variant.fact_id for variant in cited} != set(line.fact_ids):
        return "the cited variants do not belong to the cited facts"
    return None


def _added_words(line: DraftLine, variants: Iterable[FactVariant]) -> str | None:
    approved = {
        word
        for variant in variants
        if variant.id in line.variant_ids
        for word in _WORD.findall(variant.text.casefold())
    }
    added = [
        word
        for word in dict.fromkeys(_WORD.findall(line.text))
        if word.casefold() not in approved | _CONNECTORS
    ]
    return f"words that the approved text does not have: {', '.join(added)}" if added else None
