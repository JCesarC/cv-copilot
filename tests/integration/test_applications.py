"""`copilot list-applications` and `copilot update-application`."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from typer.testing import CliRunner, Result

from copilot import cli
from copilot.db import models
from copilot.domain import ApplicationStatus, CVStatus, Language, PostingSource

pytestmark = pytest.mark.integration

runner = CliRunner()


def run(*arguments: object) -> Result:
    return runner.invoke(cli.app, [str(argument) for argument in arguments])


def send(engine: Engine, company: str | None, day: int, **values: object) -> UUID:
    """Store an application, with the posting and the sent CV that it needs."""
    sent_at = datetime(2026, 1, day, 12, tzinfo=UTC)
    with Session(engine) as session:
        posting = models.Posting(
            source=PostingSource.PASTED,
            title="Backend Engineer" if company else None,
            company=company,
            raw_text="We need a backend engineer",
        )
        session.add(posting)
        session.flush()
        cv = models.CVVersion(
            posting_id=posting.id,
            template="backend",
            language=Language.EN,
            markdown="# CV",
            status=CVStatus.SENT,
            approved_at=sent_at,
        )
        session.add(cv)
        session.flush()
        application = models.Application(
            **{
                "posting_id": posting.id,
                "cv_version_id": cv.id,
                "applied_at": sent_at,
                "channel": "LinkedIn",
                "status": ApplicationStatus.APPLIED,
                **values,
            }
        )
        session.add(application)
        session.commit()
        return application.id


def stored(engine: Engine, application_id: UUID) -> models.Application:
    with Session(engine) as session:
        return session.get_one(models.Application, application_id)


def test_an_application_moves_from_applied_to_interviewing(cli_database: Engine) -> None:
    application_id = send(cli_database, "Globex Payments", 15, notes="Referred by a friend")
    other_id = send(cli_database, "Initech", 16)
    before = stored(cli_database, application_id)

    result = run("update-application", application_id, "--status", "interviewing")

    assert result.exit_code == 0, result.output
    assert "company: Globex Payments" in result.output
    assert "CHANGED\n  status: interviewing\n    was: applied\n" in result.output
    after = stored(cli_database, application_id)
    assert after.status is ApplicationStatus.INTERVIEWING
    for field in ("posting_id", "cv_version_id", "applied_at", "channel", "notes"):
        assert getattr(after, field) == getattr(before, field)
    assert stored(cli_database, other_id).status is ApplicationStatus.APPLIED
    with Session(cli_database) as session:
        assert session.get_one(models.CVVersion, after.cv_version_id).status is CVStatus.SENT


def test_a_closed_application_can_be_reopened(cli_database: Engine) -> None:
    application_id = send(cli_database, "Initech", 15, status=ApplicationStatus.REJECTED)

    assert run("update-application", application_id, "--status", "interviewing").exit_code == 0

    assert stored(cli_database, application_id).status is ApplicationStatus.INTERVIEWING


def test_new_notes_replace_the_old_ones_which_are_shown(cli_database: Engine) -> None:
    application_id = send(cli_database, "Initech", 15, notes="Ask about the team.")

    result = run("update-application", application_id, "--notes", " Call on Monday ")

    assert "  notes: Call on Monday\n    was: Ask about the team.\n" in result.output
    application = stored(cli_database, application_id)
    assert application.notes == "Call on Monday"
    assert application.status is ApplicationStatus.APPLIED

    result = run("update-application", application_id, "--notes", "")

    assert "  notes: (none)\n    was: Call on Monday\n" in result.output
    assert stored(cli_database, application_id).notes is None


def test_repeating_an_update_changes_nothing(cli_database: Engine) -> None:
    application_id = send(cli_database, "Initech", 15, notes="Call on Monday")

    result = run(
        "update-application", application_id, "--status", "applied", "--notes", "Call on Monday"
    )

    assert result.exit_code == 0
    assert "Nothing changed" in result.output
    assert "was:" not in result.output


def test_a_wrong_update_is_rejected(cli_database: Engine) -> None:
    application_id = send(cli_database, "Initech", 15)

    nothing = run("update-application", application_id)
    unknown = run("update-application", uuid4(), "--status", "offer")
    status = run("update-application", application_id, "--status", "hired")

    assert nothing.exit_code == unknown.exit_code == 1
    assert "give a status or notes" in nothing.stderr
    assert "there is no application" in unknown.stderr
    assert status.exit_code == 2
    assert stored(cli_database, application_id).status is ApplicationStatus.APPLIED


def test_applications_are_listed_from_the_newest(cli_database: Engine) -> None:
    old = send(cli_database, "Globex Payments", 10, notes="Referred by a friend")
    new = send(cli_database, "Initech", 20, status=ApplicationStatus.OFFER, channel="email")
    unnamed = send(cli_database, None, 15, status=ApplicationStatus.REJECTED)

    result = run("list-applications")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "APPLICATIONS (3)\n"
        "\n"
        "  Backend Engineer at Initech\n"
        "    offer, sent on 2026-01-20 through email\n"
        f"    ID: {new}\n"
        "\n"
        "  (title not stated) at (company not stated)\n"
        "    rejected, sent on 2026-01-15 through LinkedIn\n"
        f"    ID: {unnamed}\n"
        "\n"
        "  Backend Engineer at Globex Payments\n"
        "    applied, sent on 2026-01-10 through LinkedIn\n"
        "    notes: Referred by a friend\n"
        f"    ID: {old}\n"
    )


def test_the_list_can_show_only_some_statuses(cli_database: Engine) -> None:
    send(cli_database, "Globex Payments", 10)
    send(cli_database, "Initech", 20, status=ApplicationStatus.OFFER)
    send(cli_database, "Umbrella", 15, status=ApplicationStatus.REJECTED)

    some = run("list-applications", "--status", "applied", "--status", "offer").output

    assert "APPLICATIONS (2)" in some
    assert "Globex Payments" in some
    assert "Initech" in some
    assert "Umbrella" not in some
    assert run("list-applications", "--status", "withdrawn").output == "APPLICATIONS (0)\n"
