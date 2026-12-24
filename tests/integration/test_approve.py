"""`copilot approve` and `copilot log-application`, on CVs made by `copilot generate`."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fake_model import FakeModel
from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.orm import Session
from typer.testing import CliRunner, Result

from copilot import cli
from copilot.db import models
from copilot.domain import ApplicationStatus, CVStatus, Language
from evals.posting_analysis import POSTINGS

pytestmark = pytest.mark.integration

runner = CliRunner()
POSTING = str(POSTINGS / "backend-engineer.md")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / "cvs"


@pytest.fixture
def cv_id(approved_profile: Engine, fake: FakeModel, folder: Path) -> UUID:
    return generate(approved_profile, folder)


def generate(engine: Engine, folder: Path, *options: str) -> UUID:
    result = runner.invoke(
        cli.app, ["generate", POSTING, "--output", str(folder), *options], catch_exceptions=False
    )
    assert result.exit_code == 0, result.output
    with Session(engine) as session:
        cv_id = session.scalars(
            select(models.CVVersion.id).order_by(models.CVVersion.created_at.desc())
        ).first()
    assert cv_id is not None
    assert f"Next: copilot approve {cv_id}" in result.output
    return cv_id


def approve(cv_id: UUID, folder: Path, answer: str = "y") -> Result:
    return runner.invoke(
        cli.app, ["approve", str(cv_id), "--output", str(folder)], input=f"{answer}\n"
    )


def log(cv_id: UUID, *options: str) -> Result:
    return runner.invoke(cli.app, ["log-application", str(cv_id), *options])


def stored(engine: Engine, cv_id: UUID) -> models.CVVersion:
    with Session(engine) as session:
        return session.get_one(models.CVVersion, cv_id)


def change(engine: Engine, statement: object) -> None:
    with Session(engine) as session:
        session.execute(statement)  # type: ignore[call-overload]
        session.commit()


def test_the_diff_is_shown_and_the_cv_approved(
    approved_profile: Engine, cv_id: UUID, folder: Path
) -> None:
    result = approve(cv_id, folder)

    assert result.exit_code == 0, result.output
    for expected in (
        "for Senior Backend Engineer at Globex Payments",
        "COMPARED WITH YOUR BASE CV",
        "\nSummary\n  + Backend engineer with production experience",
        "  = Senior Backend Engineer, Acme Robotics (March 2022",
        "    ~ Cut the p95 latency",
        "        was: Reduced the p95 latency of the orders API",
        "\nProjects\n  = Trail Alerts",
        "    ~ Built a web service in Python",
        "ONLY IN YOUR BASE CV",
        f"copilot log-application {cv_id}",
    ):
        assert expected in result.output
    cv = stored(approved_profile, cv_id)
    assert cv.status is CVStatus.APPROVED
    assert cv.approved_at is not None
    assert "Written again" not in result.output


def test_saying_no_leaves_a_draft(approved_profile: Engine, cv_id: UUID, folder: Path) -> None:
    result = approve(cv_id, folder, "n")

    assert result.exit_code == 1
    assert "still a draft" in result.output
    assert stored(approved_profile, cv_id).status is CVStatus.DRAFT


def test_a_cv_is_approved_once(cv_id: UUID, folder: Path) -> None:
    assert approve(cv_id, folder).exit_code == 0

    assert "is already approved" in approve(cv_id, folder).stderr
    assert "there is no CV" in approve(uuid4(), folder).stderr


def test_a_rewritten_line_is_shown_with_its_approved_text(
    approved_profile: Engine, fake: FakeModel, no_room: None, folder: Path
) -> None:
    fake.draft = lambda line: line["approved_text"].replace("Reduced CI time", "CI time")

    result = approve(generate(approved_profile, folder), folder)

    assert "REWRITTEN, compared with the text you approved (1)" in result.output
    assert "  - Reduced CI time from 25 to 8 minutes" in result.output
    assert "  + CI time from 25 to 8 minutes" in result.output


@pytest.mark.parametrize(
    ("statement", "reason"),
    [
        (
            update(models.FactVariant)
            .where(models.FactVariant.text.startswith("Built a web service"))
            .values(approved_at=None),
            "variant_reference: cited variants that are not approved",
        ),
        (
            update(models.RoleText).values(approved_at=None),
            "variant_reference: there is no approved summary",
        ),
        (update(models.Fact).values(verified_at=None), "fact_reference: cited facts that are not"),
        (update(models.Fact).values(metrics=[]), "numbers: "),
        (
            update(models.Fact)
            .where(models.Fact.organization == "Acme Robotics")
            .values(organization="Acme Robots"),
            "a title, a date or a contact detail has changed",
        ),
        (
            update(models.FactVariant).values(approved_at=func.now()),
            "its text or its facts were edited after that",
        ),
        (
            update(models.RoleText).values(approved_at=func.now()),
            "its text or its facts were edited after that",
        ),
        (update(models.Profile).values(phone="+1 555 0199"), "a contact detail has changed"),
    ],
    ids=[
        "project variant",
        "summary",
        "unverified",
        "metrics",
        "employer",
        "variant again",
        "summary again",
        "contact",
    ],
)
def test_a_draft_that_the_facts_no_longer_support_cannot_be_approved(
    approved_profile: Engine, cv_id: UUID, folder: Path, statement: object, reason: str
) -> None:
    change(approved_profile, statement)

    result = approve(cv_id, folder)

    assert result.exit_code == 1
    assert reason in result.stderr
    assert "Generate it again: copilot generate" in result.stderr
    assert "COMPARED" not in result.output
    assert stored(approved_profile, cv_id).status is CVStatus.DRAFT


def test_the_pdf_is_the_one_of_the_approved_lines(cv_id: UUID, folder: Path) -> None:
    pdf = folder / f"{cv_id}.pdf"
    original = pdf.read_bytes()
    pdf.write_bytes(b"edited by hand")

    result = approve(cv_id, folder)

    assert result.exit_code == 0
    assert pdf.read_bytes() == original
    assert f"PDF: {pdf}\n       Written again" in result.output


def test_the_base_cv_is_the_active_one_when_approving(
    approved_profile: Engine, cv_id: UUID, folder: Path
) -> None:
    with Session(approved_profile) as session:
        old = session.scalars(select(models.BaseCV)).one()
        old.is_active = False
        session.flush()
        new = models.BaseCV(
            language=Language.EN,
            markdown="# Ada Example\n\n## Skills\n\n- Python\n",
            source_sha256="0" * 64,
            is_active=True,
        )
        session.add(new)
        session.commit()
        new_id = new.id

    result = approve(cv_id, folder)

    assert result.exit_code == 0, result.output
    assert "  + Senior Backend Engineer, Acme Robotics" in result.output
    assert stored(approved_profile, cv_id).base_cv_id == new_id


def test_without_a_base_cv_every_line_is_new(
    approved_profile: Engine, fake: FakeModel, folder: Path
) -> None:
    # The fictional profile has no base CV in Spanish.
    result = approve(generate(approved_profile, folder, "--lang", "es"), folder)

    assert result.exit_code == 0, result.output
    assert "There is no base CV in 'es'" in result.output
    assert "\nResumen\n  + Ingeniera backend" in result.output
    assert "  + Trail Alerts" in result.output
    assert " = " not in result.output


def test_an_approved_cv_can_be_logged(approved_profile: Engine, cv_id: UUID, folder: Path) -> None:
    approve(cv_id, folder)

    result = log(cv_id, "--channel", " LinkedIn ", "--notes", "Ask about the team.")

    assert result.exit_code == 0, result.output
    assert "company: Globex Payments" in result.output
    with Session(approved_profile) as session:
        application = session.scalars(select(models.Application)).one()
        cv = session.get_one(models.CVVersion, cv_id)
        assert (application.cv_version_id, application.posting_id) == (cv_id, cv.posting_id)
        assert (application.channel, application.status) == ("LinkedIn", ApplicationStatus.APPLIED)
        assert application.notes == "Ask about the team."
        assert datetime.now(UTC) - application.applied_at < timedelta(minutes=1)
        assert cv.status is CVStatus.SENT
        assert f"copilot update-application {application.id} --status" in result.output


def test_an_older_application_keeps_its_date_and_status(
    approved_profile: Engine, cv_id: UUID, folder: Path
) -> None:
    approve(cv_id, folder)

    result = log(cv_id, "--channel", "email", "--date", "2026-01-15", "--status", "interviewing")

    assert result.exit_code == 0, result.output
    assert "date: 2026-01-15" in result.output
    with Session(approved_profile) as session:
        application = session.scalars(select(models.Application)).one()
        assert application.applied_at.astimezone().date().isoformat() == "2026-01-15"
        assert application.status is ApplicationStatus.INTERVIEWING


def test_only_an_approved_cv_can_be_logged_and_only_once(
    approved_profile: Engine, cv_id: UUID, folder: Path
) -> None:
    draft = log(cv_id, "--channel", "email")
    approve(cv_id, folder)
    log(cv_id, "--channel", "email", "--date", "2026-01-15")
    again = log(cv_id, "--channel", "LinkedIn")

    assert draft.exit_code == again.exit_code == 1
    assert f"is not approved. Review it: copilot approve {cv_id}" in draft.stderr
    assert "was already sent on 2026-01-15 through email" in again.stderr
    assert "there is no CV" in log(uuid4(), "--channel", "email").stderr
    with Session(approved_profile) as session:
        assert len(session.scalars(select(models.Application)).all()) == 1


@pytest.mark.parametrize(
    ("options", "reason"),
    [
        (("--channel", " "), "the channel is empty"),
        (("--channel", "email", "--date", "2999-01-01"), "2999-01-01 is in the future"),
    ],
    ids=["channel", "future"],
)
def test_a_wrong_record_is_not_stored(
    approved_profile: Engine, cv_id: UUID, folder: Path, options: tuple[str, ...], reason: str
) -> None:
    approve(cv_id, folder)

    result = log(cv_id, *options)

    assert result.exit_code == 1
    assert reason in result.stderr
    assert stored(approved_profile, cv_id).status is CVStatus.APPROVED


def test_a_sent_cv_cannot_be_approved_again(
    approved_profile: Engine, cv_id: UUID, folder: Path
) -> None:
    approve(cv_id, folder)
    log(cv_id, "--channel", "email")
    change(approved_profile, delete(models.Application))

    assert "is already sent" in approve(cv_id, folder).stderr
    assert "was already sent" in log(cv_id, "--channel", "email").stderr
