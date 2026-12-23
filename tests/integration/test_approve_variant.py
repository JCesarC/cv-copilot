"""`copilot approve-variant` from end to end, with the real validator and the fictional profile."""

from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from copilot.cli import app
from copilot.db import models

pytestmark = pytest.mark.integration

SAMPLE = Path(__file__).parents[2] / "data" / "sample" / "profile.toml"
runner = CliRunner()


@pytest.fixture
def imported(cli_database: Engine) -> Engine:
    assert runner.invoke(app, ["ingest-facts", str(SAMPLE)], input="y\n").exit_code == 0
    return cli_database


def test_every_fictional_variant_can_be_approved(imported: Engine) -> None:
    with Session(imported) as session:
        ids = session.scalars(select(models.FactVariant.id)).all()
    assert ids

    for variant_id in ids:
        result = runner.invoke(app, ["approve-variant", str(variant_id)], input="y\n")
        assert result.exit_code == 0, result.output

    with Session(imported) as session:
        assert all(session.scalars(select(models.FactVariant.approved_at)))


def test_variant_and_fact_are_shown_before_asking(imported: Engine) -> None:
    with Session(imported) as session:
        variant = session.scalars(select(models.FactVariant)).first()
        assert variant is not None
        variant_id, text, summary = variant.id, variant.text, variant.fact.summary

    result = runner.invoke(app, ["approve-variant", str(variant_id)], input="n\n")

    assert result.exit_code == 1
    assert text in result.output
    assert summary in result.output
    with Session(imported) as session:
        assert session.get_one(models.FactVariant, variant_id).approved_at is None


def test_unsupported_number_cannot_be_approved(imported: Engine) -> None:
    with Session(imported) as session:
        variant = session.scalars(
            select(models.FactVariant).where(models.FactVariant.text.contains("35%"))
        ).one()
        variant.text = variant.text.replace("35%", "53%")
        variant_id = variant.id
        session.commit()

    result = runner.invoke(app, ["approve-variant", str(variant_id)], input="y\n")

    assert result.exit_code == 1
    assert "53%" in result.stderr
    with Session(imported) as session:
        assert session.get_one(models.FactVariant, variant_id).approved_at is None
