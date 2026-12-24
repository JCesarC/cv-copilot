"""Approval of variants, headlines and summaries (docs/spec.md, sections 4 and 7)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.domain import (
    Fact,
    FactInput,
    FactVariant,
    FactVariantInput,
    Rejection,
    RoleText,
    RoleTextInput,
    Section,
    Technology,
)


class VariantCheck(Protocol):
    def __call__(
        self,
        variant: FactVariantInput,
        fact: FactInput,
        *,
        known_technologies: Sequence[Technology],
    ) -> tuple[Rejection, ...]:
        """Apply rules 2 to 4 to a variant. The result is empty when it passes.

        `known_technologies` is the whole vocabulary, so that a real technology that the fact does
        not have is recognized as one.
        """


class Confirm(Protocol):
    def __call__(self, variant: FactVariant, fact: Fact) -> bool:
        """Show the variant next to its fact and ask the maintainer."""


class RoleTextCheck(Protocol):
    def __call__(
        self,
        role_text: RoleTextInput,
        facts: Sequence[Fact],
        *,
        known_technologies: Sequence[Technology],
        variants: Sequence[FactVariant],
    ) -> tuple[Rejection, ...]:
        """Apply rules 1 to 4 to a headline or summary. The result is empty when it passes.

        `variants` are the ones of its facts, whose localized titles the text can use.
        """


class ConfirmRoleText(Protocol):
    def __call__(self, role_text: RoleText, facts: Sequence[Fact]) -> bool:
        """Show the text next to its facts and ask the maintainer."""


class ApprovalError(Exception):
    """The text cannot be approved."""


class TextRejectedError(ApprovalError):
    def __init__(self, rejections: tuple[Rejection, ...]) -> None:
        super().__init__("\n".join(f"{r.rule}: {r.reason}" for r in rejections))
        self.rejections = rejections


def approve_variant(
    session: Session, variant_id: UUID, *, check: VariantCheck, confirm: Confirm, now: datetime
) -> bool:
    """Approve a variant, in this order: rules first, then the maintainer. The caller commits.

    The check is a required argument, so there is no way to approve a variant without validating it.
    Returns whether the maintainer said yes.
    """
    row = session.get(models.FactVariant, variant_id)
    if row is None:
        raise ApprovalError(f"there is no variant {variant_id}")
    if row.approved_at is not None:
        raise ApprovalError(f"variant {variant_id} is already approved")
    if row.fact.verified_at is None:
        raise ApprovalError(f"the fact of variant {variant_id} is not verified")

    variant, fact = FactVariant.model_validate(row), Fact.model_validate(row.fact)
    if rejections := check(variant, fact, known_technologies=_known_technologies(session)):
        raise TextRejectedError(rejections)
    if not confirm(variant, fact):
        return False
    row.approved_at = now
    return True


def approve_role_text(
    session: Session,
    text_id: UUID,
    *,
    section: Section,
    check: RoleTextCheck,
    confirm: ConfirmRoleText,
    now: datetime,
) -> bool:
    """Approve a headline or a summary in the same way as a variant. The caller commits.

    `section` is what the maintainer asked to approve, so that one is not taken for the other.
    """
    row = session.get(models.RoleText, text_id)
    if row is None or row.section is not section:
        raise ApprovalError(f"there is no {section} {text_id}")
    if row.approved_at is not None:
        raise ApprovalError(f"{section} {text_id} is already approved")

    role_text = RoleText.model_validate(row)
    facts = [Fact.model_validate(fact) for fact in row.facts]
    variants = [
        FactVariant.model_validate(variant) for fact in row.facts for variant in fact.variants
    ]
    if rejections := check(
        role_text, facts, known_technologies=_known_technologies(session), variants=variants
    ):
        raise TextRejectedError(rejections)
    if not confirm(role_text, facts):
        return False
    row.approved_at = now
    return True


def _known_technologies(session: Session) -> list[Technology]:
    return [Technology.model_validate(row) for row in session.scalars(select(models.Technology))]
