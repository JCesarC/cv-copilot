"""The demo profile files: every line they hold passes the deterministic rules, and the demo keeps
its profiles apart."""

from collections.abc import Iterable
from datetime import UTC, datetime

import pytest

from copilot.demo.profiles import PROFILE_FILES, DemoProfile
from copilot.domain import Angle, Fact, FactSource, FactVariant, Technology
from copilot.facts.profile_file import FactEntry, ProfileFile, load_profile_file
from copilot.validation import check_role_text, check_variant

VERIFIED_AT = datetime(2026, 1, 1, tzinfo=UTC)


def _known_technologies(file: ProfileFile) -> tuple[Technology, ...]:
    """What the import would know: the declared technologies, plus a technology named after every
    other term the facts use that is not a name or an alias of a declared one."""
    declared_terms = {
        term.casefold()
        for technology in file.technologies
        for term in (technology.name, *technology.aliases)
    }
    extras: dict[str, Technology] = {}
    for entry in file.facts:
        for term in entry.technologies:
            if term.casefold() not in declared_terms:
                extras.setdefault(term.casefold(), Technology(name=term))
    return (*file.technologies, *extras.values())


def _technologies_of(entry: FactEntry, known: Iterable[Technology]) -> tuple[Technology, ...]:
    """The technologies of a fact, resolved like the import does: a term is a name or an alias of
    a declared technology, or it names its own technology."""
    by_term = {
        term.casefold(): technology
        for technology in known
        for term in (technology.name, *technology.aliases)
    }
    return tuple(by_term[term.casefold()] for term in entry.technologies)


@pytest.mark.parametrize("profile", list(DemoProfile))
def test_every_profile_file_passes_the_rules(profile: DemoProfile) -> None:
    file = load_profile_file(PROFILE_FILES[profile])
    known = _known_technologies(file)
    entries = {entry.key: entry for entry in file.facts}

    for entry in file.facts:
        fact = entry.to_fact(_technologies_of(entry, known))
        for variant in entry.variants:
            assert check_variant(variant, fact, known_technologies=known) == ()

    for section, text_entry in file.role_texts:
        cited = [entries[key] for key in text_entry.facts]
        facts = [
            Fact(
                **entry.to_fact(_technologies_of(entry, known)).model_dump(),
                id=entry.id,
                source=FactSource.IMPORT,
                verified_at=VERIFIED_AT,
            )
            for entry in cited
        ]
        variants = [
            FactVariant(
                **variant.model_dump(),
                id=entry.variant_id(variant),
                fact_id=entry.id,
                approved_at=None,
            )
            for entry in cited
            for variant in entry.variants
        ]
        role_text = text_entry.to_role_text(section)
        assert check_role_text(role_text, facts, known_technologies=known, variants=variants) == ()


def test_the_junior_profile_file_holds_what_the_card_asks() -> None:
    file = load_profile_file(PROFILE_FILES[DemoProfile.JUNIOR_FULL_STACK])

    assert len(file.facts) == 10
    assert len(file.headlines) == 3
    assert len(file.summaries) == 3
    for entry in file.facts:
        for variant in entry.variants:
            assert variant.angle in (Angle.FULL_STACK, Angle.ANY)


def test_no_two_profiles_share_an_email() -> None:
    emails = []
    for path in PROFILE_FILES.values():
        file = load_profile_file(path)
        assert file.profile is not None
        emails.append(file.profile.email)
    assert len(emails) == len(set(emails))
