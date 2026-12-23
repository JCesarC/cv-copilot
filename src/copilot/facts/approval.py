"""Approval of a variant (docs/spec.md, sections 4 and 7)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.domain import Fact, FactInput, FactVariant, FactVariantInput, Rejection, Technology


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


class ApprovalError(Exception):
    """The variant cannot be approved."""


class VariantRejectedError(ApprovalError):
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
    technologies = [
        Technology.model_validate(technology)
        for technology in session.scalars(select(models.Technology))
    ]
    if rejections := check(variant, fact, known_technologies=technologies):
        raise VariantRejectedError(rejections)
    if not confirm(variant, fact):
        return False
    row.approved_at = now
    return True
