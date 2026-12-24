"""Record where a CV was sent and what came of it (docs/spec.md, sections 5 and 8)."""

from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.domain import ApplicationStatus, CVStatus


class ApplicationError(Exception):
    """The application cannot be recorded or updated."""


@dataclass(frozen=True)
class FieldChange:
    """A value of an application before and after an update."""

    field: str
    old: str | None
    new: str | None


def log_application(
    session: Session,
    cv_id: UUID,
    *,
    channel: str,
    applied_at: datetime,
    now: datetime,
    status: ApplicationStatus = ApplicationStatus.APPLIED,
    notes: str | None = None,
) -> models.Application:
    """Record that an approved CV was sent, and mark it as sent. The caller commits.

    The posting is the one that the CV was generated for, so the two can never disagree.
    """
    cv = session.get(models.CVVersion, cv_id)
    if cv is None:
        raise ApplicationError(f"there is no CV {cv_id}")
    if cv.status is CVStatus.DRAFT:
        raise ApplicationError(f"CV {cv_id} is not approved. Review it: copilot approve {cv_id}")
    if cv.status is CVStatus.SENT:
        sent = session.scalars(
            select(models.Application).where(models.Application.cv_version_id == cv_id)
        ).first()
        when = f" on {sent.applied_at.astimezone():%Y-%m-%d} through {sent.channel}" if sent else ""
        raise ApplicationError(f"CV {cv_id} was already sent{when}")
    channel = channel.strip()
    if not channel:
        raise ApplicationError("the channel is empty")
    if applied_at > now:
        raise ApplicationError(f"{applied_at:%Y-%m-%d} is in the future")

    application = models.Application(
        posting_id=cv.posting_id,
        cv_version_id=cv_id,
        applied_at=applied_at,
        channel=channel,
        status=status,
        notes=_clean_notes(notes),
    )
    session.add(application)
    cv.status = CVStatus.SENT
    session.flush()
    return application


def update_application(
    session: Session,
    application_id: UUID,
    *,
    status: ApplicationStatus | None = None,
    notes: str | None = None,
) -> tuple[models.Application, tuple[FieldChange, ...]]:
    """Change the status or the notes, and return what changed. The caller commits.

    What is None stays as it is, and empty notes remove the stored ones. Any status can follow any
    other: a company may reopen a rejected application, and a mistake has to be easy to correct.
    """
    if status is None and notes is None:
        raise ApplicationError("there is nothing to change: give a status or notes")
    application = session.get(models.Application, application_id)
    if application is None:
        raise ApplicationError(f"there is no application {application_id}")

    changes = []
    if status is not None and status is not application.status:
        changes.append(FieldChange("status", application.status, status))
        application.status = status
    if notes is not None and (cleaned := _clean_notes(notes)) != application.notes:
        changes.append(FieldChange("notes", application.notes, cleaned))
        application.notes = cleaned
    session.flush()
    return application, tuple(changes)


def list_applications(
    session: Session, statuses: Collection[ApplicationStatus] = ()
) -> Sequence[tuple[models.Application, models.Posting]]:
    """The applications with one of these statuses, or all of them, the newest first."""
    query = (
        select(models.Application, models.Posting)
        .join(models.Posting, models.Application.posting_id == models.Posting.id)
        .order_by(models.Application.applied_at.desc(), models.Application.id)
    )
    if statuses:
        query = query.where(models.Application.status.in_(statuses))
    return [(application, posting) for application, posting in session.execute(query)]


def _clean_notes(notes: str | None) -> str | None:
    return (notes or "").strip() or None


def describe_application(application: models.Application, posting: models.Posting) -> Iterator[str]:
    yield f"APPLICATION {application.id}"
    yield f"  title: {posting.title or '(not stated)'}"
    yield f"  company: {posting.company or '(not stated)'}"
    yield f"  CV: {application.cv_version_id}"
    yield f"  date: {application.applied_at.astimezone():%Y-%m-%d}"
    yield f"  channel: {application.channel}"
    yield f"  status: {application.status}"
    if application.notes:
        yield f"  notes: {application.notes}"


def describe_changes(changes: Sequence[FieldChange]) -> Iterator[str]:
    """What an update replaced. The old notes are not stored anywhere else."""
    if not changes:
        yield "Nothing changed: the application already had those values."
        return
    yield "CHANGED"
    for change in changes:
        yield f"  {change.field}: {change.new or '(none)'}"
        yield f"    was: {change.old or '(none)'}"


def describe_applications(
    rows: Sequence[tuple[models.Application, models.Posting]],
) -> Iterator[str]:
    yield f"APPLICATIONS ({len(rows)})"
    for application, posting in rows:
        title = posting.title or "(title not stated)"
        company = posting.company or "(company not stated)"
        yield ""
        yield f"  {title} at {company}"
        yield (
            f"    {application.status}, sent on {application.applied_at.astimezone():%Y-%m-%d}"
            f" through {application.channel}"
        )
        if application.notes:
            yield f"    notes: {application.notes}"
        yield f"    ID: {application.id}"
