"""A sample profile in memory, read from its file, without a database."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import UUID

from copilot.domain import (
    Fact,
    FactSource,
    FactVariant,
    Language,
    Role,
    RoleText,
    Section,
    Technology,
)
from copilot.facts.profile_file import load_profile_file
from copilot.facts.technologies import TechnologyCatalog


@dataclass(frozen=True)
class SampleProfile:
    facts: dict[str, Fact]
    """By key."""
    variants: tuple[FactVariant, ...]
    technologies: tuple[Technology, ...]
    role_texts: tuple[RoleText, ...]
    """Headlines and summaries."""

    def role_text(self, section: Section, role: Role, language: Language) -> RoleText | None:
        wanted = (section, role, language)
        return next((t for t in self.role_texts if (t.section, t.role, t.language) == wanted), None)

    def key(self, fact_id: UUID) -> str:
        return next(key for key, fact in self.facts.items() if fact.id == fact_id)


def load_profile(path: Path, verified_at: datetime) -> SampleProfile:
    """Every fact and text of the file counts as verified on that date."""
    file = load_profile_file(path)
    catalog = TechnologyCatalog([], file.technologies)
    facts, variants = {}, []
    for entry in file.facts:
        stated = entry.to_fact([catalog.resolve(name) for name in entry.technologies])
        # By attributes, so that values that were already checked are not serialized and read again.
        values = {name: getattr(stated, name) for name in type(stated).model_fields}
        facts[entry.key] = Fact(
            id=entry.id,
            source=FactSource.IMPORT,
            verified_at=verified_at,
            **values,
        )
        for variant in entry.variants:
            variants.append(
                FactVariant(
                    id=entry.variant_id(variant),
                    fact_id=entry.id,
                    approved_at=verified_at,
                    **variant.model_dump(),
                )
            )
    role_texts = tuple(
        RoleText(
            id=entry.id(section),
            approved_at=verified_at,
            **entry.to_role_text(section).model_dump(),
        )
        for section, entry in file.role_texts
    )
    return SampleProfile(facts, tuple(variants), tuple(catalog.changes()), role_texts)
