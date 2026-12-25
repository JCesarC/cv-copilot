"""Courses and certifications proposed one at a time, for example by a model over MCP.

A proposal is stored as an unverified fact with a variant that nobody approved, so no search, CV or
text of the maintainer can use it. Only `verify_fact`, which asks the maintainer, changes that
(docs/spec.md, section 8).
"""

import json
import re
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from copilot.db import models
from copilot.domain import (
    Angle,
    DatePrecision,
    Evidence,
    EvidenceKind,
    Fact,
    FactInput,
    FactKind,
    FactSource,
    FactVariant,
    FactVariantInput,
    Language,
    Technology,
)
from copilot.facts.approval import ApprovalError, TextRejectedError, VariantCheck
from copilot.facts.ingest import write_technologies
from copilot.facts.profile_file import FactEntry, ProfileFileError, fact_id
from copilot.facts.technologies import TechnologyCatalog, load_known_technologies

CREDENTIAL_KINDS = (FactKind.CERTIFICATION, FactKind.COURSE)

_KEY_LENGTH = 80

_IN_PROGRESS = {Language.EN: "in progress", Language.ES: "en curso"}


class CredentialError(Exception):
    """The proposal cannot be stored. The message says what to change."""


@dataclass(frozen=True)
class Proposal:
    fact: models.Fact
    already_proposed: bool
    """The same proposal was stored before, so nothing was written."""


def propose_credential(
    session: Session,
    *,
    kind: FactKind,
    title: str,
    organization: str,
    language: Language,
    completed_on: str | None,
    expires_on: str | None,
    in_progress: bool,
    summary: str | None,
    technologies: Sequence[str],
    evidence: str | None,
    check: VariantCheck,
    today: date,
) -> Proposal:
    """Store a course or certification as unverified. The caller commits.

    Dates are written as in the profile file: 2025, "2025-06" or "2025-06-15". The line that a CV
    would show is built from the title and the organization, so no model words it.
    """
    title, organization = " ".join(title.split()), " ".join(organization.split())
    if kind not in CREDENTIAL_KINDS:
        raise CredentialError("only a course or a certification can be added here")
    if not title or not organization:
        raise CredentialError("a credential needs a title and the organization that issued it")
    if in_progress and (kind is not FactKind.COURSE or completed_on):
        raise CredentialError("only a course without a completion date can be in progress")
    if not in_progress and not completed_on:
        raise CredentialError(
            "give completed_on (the issue date of a certification), or in_progress for a course"
            " that is not finished"
        )
    base = _slug(f"{title} {organization}")
    line = f"{title}, {organization}"
    if in_progress:
        line += f" ({_IN_PROGRESS[language]})"  # The rules require the line to say it.
    data = {
        "key": base,
        "kind": kind,
        "language": language,
        "organization": organization,
        "title": title,
        "end_date": completed_on,
        "expires_on": expires_on,
        "summary": summary or title,
        "evidence": (_evidence(evidence),) if evidence else (),
        "technologies": tuple(technologies),
        "variants": ({"language": language, "angle": Angle.ANY, "text": line},),
    }
    try:
        entry = FactEntry.model_validate({k: v for k, v in data.items() if v is not None})
        catalog = TechnologyCatalog(_all_technologies(session), ())
        resolved = {t.name: t for t in map(catalog.resolve, entry.technologies)}
        fact = entry.to_fact(resolved.values())
    except ValidationError as error:
        raise CredentialError("; ".join(str(detail["msg"]) for detail in error.errors())) from error
    except ProfileFileError as error:
        raise CredentialError(str(error)) from error
    if fact.end_date and fact.end_date > today:
        raise CredentialError(
            "completed_on is in the future. A course that is not finished is in_progress"
        )

    if stored := _same_credential(session, fact):
        return Proposal(stored, already_proposed=True)

    [variant] = entry.variants
    known = [*load_known_technologies(session), *fact.technologies]
    if rejections := check(variant, fact, known_technologies=known):
        reasons = "; ".join(item.reason for item in rejections)
        raise CredentialError(f"the line '{variant.text}' says more than the fact shows: {reasons}")

    id_, key = _free_key(session, base, fact)
    rows = write_technologies(session, catalog)
    row = models.Fact(
        id=id_,
        source=FactSource.MCP,
        technologies=[rows[technology.name.lower()] for technology in fact.technologies],
        variants=[
            models.FactVariant(
                id=entry.model_copy(update={"key": key}).variant_id(variant),
                language=variant.language,
                angle=variant.angle,
                text=variant.text,
            )
        ],
        **{name: getattr(fact, name) for name in FactInput.model_fields if name != "technologies"},
    )
    session.add(row)
    session.flush()
    return Proposal(row, already_proposed=False)


def _evidence(reference: str) -> Evidence:
    reference = reference.strip()
    is_link = reference.lower().startswith(("http://", "https://"))
    kind = EvidenceKind.LINK if is_link else EvidenceKind.DOCUMENT
    try:
        return Evidence(kind=kind, reference=reference)
    except ValidationError as error:
        raise CredentialError(f"the evidence is not a valid link: {reference}") from error


def _all_technologies(session: Session) -> list[Technology]:
    return [Technology.model_validate(row) for row in session.scalars(select(models.Technology))]


def _same_credential(session: Session, fact: FactInput) -> models.Fact | None:
    """The stored proposal that says the same, or an error if the credential clashes with one."""
    rows = session.scalars(
        select(models.Fact)
        .where(models.Fact.kind.in_(CREDENTIAL_KINDS))
        .options(selectinload(models.Fact.technologies), selectinload(models.Fact.variants))
    )
    for row in rows:
        if (_folded(row.title), _folded(row.organization)) != (
            _folded(fact.title),
            _folded(fact.organization),
        ):
            continue
        same_dates = (row.kind, row.end_date, row.expires_on) == (
            fact.kind,
            fact.end_date,
            fact.expires_on,
        )
        if row.verified_at is not None:
            if same_dates:
                raise CredentialError(f"it is already a verified fact ({row.id})")
            if row.kind is FactKind.COURSE and row.end_date is None:
                # A second fact would leave the CV saying both that it is and is not finished.
                raise CredentialError(
                    f"it is in the fact base as in progress ({row.id}). The maintainer updates its"
                    " entry in the profile file and runs `copilot ingest-facts`"
                )
            continue  # A renewal, or the same course taken again.
        stored = Fact.model_validate(row)
        said = ("language", "date_precision", "summary", "evidence")
        if (
            same_dates
            and all(getattr(stored, name) == getattr(fact, name) for name in said)
            and {t.name for t in stored.technologies} == {t.name for t in fact.technologies}
        ):
            return row
        raise CredentialError(
            f"it is already proposed with other details ({row.id}). To replace it, the maintainer"
            f" runs `copilot verify-fact {row.id} --discard` and you propose it again"
        )
    return None


def _folded(value: str | None) -> str:
    return " ".join((value or "").split()).casefold()


def _slug(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = "-".join(re.findall(r"[a-z0-9]+", ascii_text.lower()))
    return slug[:_KEY_LENGTH].strip("-") or "credential"


def _keys(base: str, fact: FactInput) -> Iterator[str]:
    """Every key that a credential can have had, in the order they are taken."""
    yield base
    if fact.end_date:
        yield f"{base}-{fact.end_date.year}"
        yield f"{base}-{fact.end_date.isoformat()}"
    yield from (f"{base}-{number}" for number in range(2, 10))


def _free_key(session: Session, base: str, fact: FactInput) -> tuple[UUID, str]:
    for key in _keys(base, fact):
        if session.get(models.Fact, fact_id(key)) is None:
            return fact_id(key), key
    raise CredentialError(f"there are too many facts with the key {base}")


class ConfirmFact(Protocol):
    def __call__(self, fact: Fact, variants: Sequence[FactVariant]) -> bool:
        """Show the fact and the lines that it brings, and ask the maintainer."""


def verify_fact(
    session: Session,
    id_: UUID,
    *,
    check: VariantCheck,
    confirm: ConfirmFact,
    now: datetime,
) -> models.Fact | None:
    """Verify a proposed fact and approve the lines that came with it. The caller commits.

    The lines pass the rules first, as in `approve_variant`. Returns the fact, or None if the
    maintainer said no.
    """
    row = _unverified(session, id_)
    fact = Fact.model_validate(row)
    variants = [FactVariant.model_validate(variant) for variant in row.variants]
    known = load_known_technologies(session)
    for variant in variants:
        line: FactVariantInput = variant
        if rejections := check(line, fact, known_technologies=[*known, *fact.technologies]):
            raise TextRejectedError(rejections)
    if not confirm(fact, variants):
        return None
    row.verified_at = now
    for variant_row in row.variants:
        variant_row.approved_at = now
    return row


def discard_fact(session: Session, id_: UUID, *, confirm: ConfirmFact) -> bool:
    """Delete a proposal that the maintainer does not want. The caller commits.

    Only a fact that was never verified can go: nothing can have used it.
    """
    row = _unverified(session, id_)
    variants = [FactVariant.model_validate(variant) for variant in row.variants]
    if not confirm(Fact.model_validate(row), variants):
        return False
    technologies = list(row.technologies)
    session.delete(row)
    session.flush()
    for technology in technologies:
        # A name that only the proposal brought. With aliases or a group, the maintainer chose it.
        used = select(models.Fact.id).where(models.Fact.technologies.contains(technology))
        if not (technology.aliases or technology.category or session.scalar(used.limit(1))):
            session.delete(technology)
    return True


def _unverified(session: Session, id_: UUID) -> models.Fact:
    row = session.get(models.Fact, id_, with_for_update=True)
    if row is None:
        raise ApprovalError(f"there is no fact {id_}")
    if row.verified_at is not None:
        raise ApprovalError(f"fact {id_} is already verified")
    return row


def pending_facts(session: Session) -> Sequence[models.Fact]:
    return session.scalars(
        select(models.Fact)
        .where(models.Fact.verified_at.is_(None))
        .order_by(models.Fact.title, models.Fact.id)
    ).all()


def format_date(value: date, precision: DatePrecision) -> str:
    """A date as the profile file writes it, with no more than what is known."""
    lengths = {DatePrecision.YEAR: 4, DatePrecision.MONTH: 7, DatePrecision.DAY: 10}
    return value.isoformat()[: lengths[precision]]


def profile_entry(row: models.Fact) -> list[str] | None:
    """The TOML of a credential for the profile file, which keeps the fact under the same ID.

    None if the key cannot be told: the fact did not come from `propose_credential`.
    """
    fact = Fact.model_validate(row)
    base = _slug(f"{fact.title} {fact.organization}")
    key = next((key for key in _keys(base, fact) if fact_id(key) == fact.id), None)
    if key is None:
        return None
    lines = ["[[facts]]", f"key = {_toml(key)}"]
    for name, value in (
        ("kind", fact.kind),
        ("language", fact.language),
        ("organization", fact.organization),
        ("title", fact.title),
    ):
        lines.append(f"{name} = {_toml(value or '')}")
    for name, day in (("end_date", fact.end_date), ("expires_on", fact.expires_on)):
        if day and fact.date_precision:
            written = format_date(day, fact.date_precision)
            lines.append(f"{name} = {written if len(written) == 4 else _toml(written)}")
    lines.append(f"summary = {_toml(fact.summary)}")
    if fact.technologies:
        lines.append(f"technologies = [{', '.join(_toml(t.name) for t in fact.technologies)}]")
    if fact.evidence:
        items = ", ".join(
            f"{{ kind = {_toml(item.kind)}, reference = {_toml(item.reference)} }}"
            for item in fact.evidence
        )
        lines.append(f"evidence = [{items}]")
    for variant in row.variants:
        lines += [
            "",
            "  [[facts.variants]]",
            f"  language = {_toml(variant.language)}",
            f"  angle = {_toml(variant.angle)}",
            f"  text = {_toml(variant.text)}",
        ]
    return lines


def _toml(value: str) -> str:
    """A TOML basic string. JSON escapes are valid in one."""
    return json.dumps(str(value), ensure_ascii=False).replace("\x7f", "\\u007f")
