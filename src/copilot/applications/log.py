"""Record where a CV was sent (docs/spec.md, sections 5 and 8)."""

from collections.abc import Iterator
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.domain import ApplicationStatus, CVStatus


class ApplicationError(Exception):
    """The application cannot be recorded."""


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
        notes=(notes or "").strip() or None,
    )
    session.add(application)
    cv.status = CVStatus.SENT
    session.flush()
    return application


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
