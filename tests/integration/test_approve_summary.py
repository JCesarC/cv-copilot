"""`approve-summary` and `approve-headline`, with the real validator and the fictional profile."""

from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session
from typer.testing import CliRunner, Result

from copilot.cli import app
from copilot.db import models
from copilot.domain import Language, Role, Section

pytestmark = pytest.mark.integration

SAMPLE = Path(__file__).parents[2] / "data" / "sample" / "profile.toml"
runner = CliRunner()


@pytest.fixture
def imported(cli_database: Engine) -> Engine:
    assert runner.invoke(app, ["ingest-facts", str(SAMPLE)], input="y\n").exit_code == 0
    return cli_database


def approve(summary_id: UUID, answer: str = "y") -> Result:
    return runner.invoke(app, ["approve-summary", str(summary_id)], input=f"{answer}\n")


def edit(engine: Engine, text: str) -> UUID:
    """Give the English backend summary another text, and return its ID."""
    with Session(engine) as session:
        summary = session.scalars(
            select(models.RoleText).where(
                models.RoleText.section == Section.SUMMARY,
                models.RoleText.role == Role.BACKEND,
                models.RoleText.language == Language.EN,
            )
        ).one()
        summary.text = text
        session.commit()
        return summary.id


def is_approved(engine: Engine, summary_id: UUID) -> bool:
    with Session(engine) as session:
        return session.get_one(models.RoleText, summary_id).approved_at is not None


def ids_of(engine: Engine, section: Section) -> list[UUID]:
    with Session(engine) as session:
        query = select(models.RoleText.id).where(models.RoleText.section == section)
        return list(session.scalars(query))


def test_every_fictional_summary_can_be_approved_once(imported: Engine) -> None:
    ids = ids_of(imported, Section.SUMMARY)
    assert ids

    for summary_id in ids:
        result = approve(summary_id)
        assert result.exit_code == 0, result.output
        assert is_approved(imported, summary_id)

    assert "already approved" in approve(ids[0]).stderr
    assert "there is no summary" in approve(uuid4()).stderr


def test_summary_and_all_its_facts_are_shown_before_asking(imported: Engine) -> None:
    summary_id = edit(imported, "Backend engineer.")

    result = approve(summary_id, "n")

    assert result.exit_code == 1
    assert "SUMMARY [backend/en]\n  Backend engineer." in result.output
    assert "Designed the event pipeline" in result.output
    assert "Reduced the p95 latency" in result.output
    assert not is_approved(imported, summary_id)


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Backend engineer with 7 years of experience.", "7 years"),
        ("Backend engineer with experience in Terraform.", "Terraform"),
        ("Backend engineer at Globex.", "Globex"),
        ("Principal backend engineer.", "Principal backend engineer"),
        ("Backend engineer since 2015.", "2015"),
    ],
    ids=["number", "technology of another fact", "employer", "title", "date"],
)
def test_unsupported_claim_cannot_be_approved(imported: Engine, text: str, reason: str) -> None:
    summary_id = edit(imported, text)

    result = approve(summary_id)

    assert result.exit_code == 1
    assert reason in result.stderr
    assert not is_approved(imported, summary_id)


def test_summary_of_an_unverified_fact_cannot_be_approved(imported: Engine) -> None:
    summary_id = edit(imported, "Backend engineer.")
    with Session(imported) as session:
        session.execute(update(models.Fact).values(verified_at=None))
        session.commit()

    assert "not verified" in approve(summary_id).stderr


def test_every_fictional_headline_can_be_approved_by_its_own_command(imported: Engine) -> None:
    ids = ids_of(imported, Section.HEADLINE)
    assert ids

    assert "there is no summary" in approve(ids[0]).stderr
    for headline_id in ids:
        result = runner.invoke(app, ["approve-headline", str(headline_id)], input="y\n")
        assert result.exit_code == 0, result.output
        assert "HEADLINE [" in result.output
        assert is_approved(imported, headline_id)
