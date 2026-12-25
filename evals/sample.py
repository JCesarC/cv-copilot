"""The fictional profile in memory, as if it had been imported and every variant approved."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from copilot.domain import (
    Contact,
    DraftLine,
    Fact,
    FactSource,
    FactVariant,
    Language,
    PostingRequirement,
    Role,
    RoleText,
    Section,
    Technology,
)
from copilot.facts.profile_file import load_profile_file
from copilot.facts.technologies import TechnologyCatalog
from copilot.pipeline.graph import TailoringInput
from copilot.pipeline.roles import role_from_title
from copilot.render import build_document, count_pages
from evals.posting_analysis import ROOT, Case

PROFILE = ROOT / "data" / "sample" / "profile.toml"
CONTACT = Contact(full_name="Ada Example", email="ada@example.com")
NOW = datetime(2026, 1, 15, tzinfo=UTC)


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


def load_sample_profile(path: Path = PROFILE) -> SampleProfile:
    file = load_profile_file(path)
    catalog = TechnologyCatalog([], file.technologies)
    facts, variants = {}, []
    for entry in file.facts:
        stated = entry.to_fact([catalog.resolve(name) for name in entry.technologies])
        # By attributes, so that values that were already checked are not serialized and read again.
        values = {name: getattr(stated, name) for name in type(stated).model_fields}
        facts[entry.key] = Fact(id=entry.id, source=FactSource.IMPORT, verified_at=NOW, **values)
        for variant in entry.variants:
            variants.append(
                FactVariant(
                    id=entry.variant_id(variant),
                    fact_id=entry.id,
                    approved_at=NOW,
                    **variant.model_dump(),
                )
            )
    role_texts = tuple(
        RoleText(id=entry.id(section), approved_at=NOW, **entry.to_role_text(section).model_dump())
        for section, entry in file.role_texts
    )
    return SampleProfile(facts, tuple(variants), tuple(catalog.changes()), role_texts)


def every_character_counts(lines: Sequence[DraftLine]) -> int:
    """A page counter for which every cut saves room, so that the drafting model is asked.

    The fictional CVs fit in one page with their approved texts, and then no line is drafted.
    """
    return sum(len(line.text) for line in lines)


def tailoring_input(
    case: Case, profile: SampleProfile, *, language: Language = Language.EN
) -> TailoringInput:
    """What `generate` gives to the graph, without a database.

    The search is replaced by offering every fact for every requirement, which 13 facts allow.
    """
    requirements = tuple(
        PostingRequirement(
            id=uuid5(NAMESPACE_URL, f"{case.posting}/{number}"), **requirement.model_dump()
        )
        for number, requirement in enumerate(case.requirements)
    )
    facts = tuple(profile.facts.values())
    role = role_from_title(case.expected.title)
    everything = {fact.id: 0.0 for fact in profile.facts.values()}
    return TailoringInput(
        requirements=requirements,
        candidates={requirement.id: everything for requirement in requirements},
        facts=facts,
        variants=profile.variants,
        technologies=profile.technologies,
        language=language,
        role=role,
        count_pages=lambda lines: count_pages(
            build_document(
                lines,
                facts,
                language=language,
                variants=profile.variants,
                technologies=profile.technologies,
            ),
            CONTACT,
        ),
        today=date(2026, 1, 15),
        headline=profile.role_text(Section.HEADLINE, role, language),
        summary=profile.role_text(Section.SUMMARY, role, language),
    )
