"""The fictional profile in memory, as if it had been imported and every variant approved."""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from copilot.demo.sample import SampleProfile, load_profile
from copilot.domain import (
    Contact,
    DraftLine,
    Language,
    PostingRequirement,
    Section,
)
from copilot.pipeline.graph import TailoringInput
from copilot.pipeline.roles import role_from_title
from copilot.render import build_document, count_pages
from evals.posting_analysis import ROOT, Case

PROFILE = ROOT / "data" / "sample" / "profile.toml"
CONTACT = Contact(full_name="Ada Example", email="ada@example.com")
NOW = datetime(2026, 1, 15, tzinfo=UTC)


def load_sample_profile(path: Path = PROFILE) -> SampleProfile:
    return load_profile(path, NOW)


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
