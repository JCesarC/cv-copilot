"""`copilot generate` from end to end, with prepared answers instead of the models."""

from collections.abc import Sequence
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from fake_model import FakeModel
from pypdf import PdfReader
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from copilot import cli
from copilot.db import models
from copilot.db.models import EMBEDDING_DIMENSIONS
from copilot.domain import CoverageStatus, CVStatus, LineRule, LineStatus
from copilot.pipeline.analysis import AnalysisResult
from evals.posting_analysis import POSTINGS, load_cases
from evals.sample import PROFILE

pytestmark = pytest.mark.integration

runner = CliRunner()
CASE = next(case for case in load_cases() if case.posting == "backend-engineer.md")
POSTING = str(POSTINGS / CASE.posting)
TUNING = "Strong SQL, and experience tuning PostgreSQL in production"
CONTACT = ("Ada Example", "ada@example.com", "+1 555 0100", "Springfield")


class SameEmbedder:
    """Every text is equally close, so only the words decide."""

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0, *[0.0] * (EMBEDDING_DIMENSIONS - 1)] for _ in texts]

    embed_queries = embed_documents


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeModel:
    fake = FakeModel(support={TUNING: ("Reduced the p95 latency",)})
    client = fake.server().client()
    monkeypatch.setattr(cli, "create_client", lambda: client)
    monkeypatch.setattr(cli, "LocalEmbedder", SameEmbedder)
    monkeypatch.setattr(
        cli, "analyze_posting", lambda client, text: AnalysisResult(CASE.expected, ())
    )
    return fake


@pytest.fixture
def imported(cli_database: Engine) -> Engine:
    """The fictional profile, with every variant approved."""
    assert runner.invoke(cli.app, ["ingest-facts", str(PROFILE)], input="y\n").exit_code == 0
    with Session(cli_database) as session:
        session.execute(update(models.FactVariant).values(approved_at=datetime.now(UTC)))
        session.execute(update(models.Summary).values(approved_at=datetime.now(UTC)))
        session.commit()
    return cli_database


def generate(output: Path, posting: str = POSTING, *options: str) -> str:
    result = runner.invoke(
        cli.app, ["generate", posting, "--output", str(output), *options], catch_exceptions=False
    )
    assert result.exit_code == 0, result.output
    return result.output


def fail(output: Path, posting: str = POSTING, *options: str) -> str:
    result = runner.invoke(cli.app, ["generate", posting, "--output", str(output), *options])
    assert result.exit_code == 1, result.output
    return result.stderr


def count(engine: Engine, model: type[models.Base]) -> int:
    with Session(engine) as session:
        return session.scalars(select(func.count()).select_from(model)).one()


def test_a_posting_becomes_a_stored_cv(imported: Engine, fake: FakeModel, tmp_path: Path) -> None:
    output = generate(tmp_path / "cvs")

    with Session(imported) as session:
        cv = session.scalars(select(models.CVVersion)).one()
        base_cv = session.scalars(select(models.BaseCV)).one()
        lines = session.scalars(select(models.CVLine).order_by(models.CVLine.position)).all()
        assert (cv.status, cv.template, cv.language) == (CVStatus.DRAFT, "backend", "en")
        assert cv.base_cv_id == base_cv.id
        assert cv.pdf_key == f"{cv.id}.pdf"
        assert (tmp_path / "cvs" / f"{cv.id}.md").read_text() == cv.markdown
        assert all(line.status is LineStatus.ACCEPTED and line.fact_ids for line in lines)
        assert [line.position for line in lines] == list(range(1, len(lines) + 1))
        pdf = PdfReader(BytesIO((tmp_path / "cvs" / cv.pdf_key).read_bytes()))
        text = " ".join(" ".join(page.extract_text() for page in pdf.pages).split())
        assert "Ada Example" in text
        for line in lines:
            assert line.text in cv.markdown
        assert "400,000 messages a day" in text
    assert str(cv.id) in output
    assert "NOT USED" not in output


def test_coverage_is_stored_and_shown(imported: Engine, fake: FakeModel, tmp_path: Path) -> None:
    output = generate(tmp_path)

    assert "COVERAGE (1 covered, 0 partial, 6 gap)" in output
    assert f"[covered] {TUNING} (must)" in output
    with Session(imported) as session:
        assert session.scalars(select(func.count()).select_from(models.Coverage)).one() == 7
        supported = session.scalars(
            select(models.Coverage).where(models.Coverage.status == CoverageStatus.COVERED)
        ).one()
        fact = session.scalars(select(models.CoverageFact)).one()
        assert fact.requirement_id == supported.requirement_id
        assert fact.score > 0


def test_contact_details_never_reach_the_model(
    imported: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    generate(tmp_path)

    assert len(fake.calls) == 3
    for value in CONTACT:
        assert value not in str(fake.calls)


def test_generating_again_replaces_the_coverage_and_keeps_both_cvs(
    imported: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    generate(tmp_path)
    with Session(imported) as session:
        posting_id = str(session.scalars(select(models.Posting.id)).one())
    fake.support = {}

    output = generate(tmp_path, posting_id)

    assert "0 covered" in output
    assert count(imported, models.Coverage) == 7
    assert count(imported, models.CoverageFact) == 0
    assert count(imported, models.CVVersion) == 2
    assert count(imported, models.Posting) == 1
    assert len(list(tmp_path.glob("*.pdf"))) == 2


def test_dropped_and_rewritten_lines_are_shown_and_stored(
    imported: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    fake.judge = lambda line: "It says too much." if "carriers" in line["text"] else None
    fake.draft = lambda line: line["approved_text"].replace("Reduced CI time", "CI time")

    output = generate(tmp_path)

    assert "REWRITTEN, compared with the text you approved (1)" in output
    assert "+ CI time from 25 to 8 minutes" in output
    assert "DROPPED, because every draft failed the checks (1)" in output
    assert "meaning: It says too much." in output
    with Session(imported) as session:
        dropped = session.scalars(
            select(models.CVLine).where(models.CVLine.status == LineStatus.DROPPED)
        ).one()
        assert (dropped.position, dropped.attempts) == (None, 3)
        assert dropped.rejection is not None
        assert dropped.rejection.rule is LineRule.MEANING
        assert dropped.text not in session.scalars(select(models.CVVersion.markdown)).one()


def summary_line(engine: Engine) -> models.CVLine | None:
    with Session(engine) as session:
        return session.scalars(
            select(models.CVLine).where(models.CVLine.section == "summary")
        ).one_or_none()


def test_the_cv_opens_with_the_approved_summary_of_the_role(
    imported: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    output = generate(tmp_path)

    line = summary_line(imported)
    assert line is not None
    assert (line.position, line.status, len(line.fact_ids)) == (1, LineStatus.ACCEPTED, 2)
    assert line.text.startswith("Backend engineer with production experience")
    with Session(imported) as session:
        markdown = session.scalars(select(models.CVVersion.markdown)).one()
    assert f"## Summary\n\n{line.text}\n\n## Skills" in markdown
    assert "ROLE backend (choose another with --role)" in output
    assert "The CV opens with the summary that you approved" in output


def test_another_role_can_be_chosen(imported: Engine, fake: FakeModel, tmp_path: Path) -> None:
    output = generate(tmp_path, POSTING, "--role", "cloud")

    line = summary_line(imported)
    assert line is not None
    assert line.text.startswith("Engineer with cloud migration experience")
    assert "ROLE cloud" in output


def test_a_role_without_an_approved_summary_is_reported(
    imported: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    missing = generate(tmp_path, POSTING, "--role", "full_stack")
    with Session(imported) as session:
        session.execute(update(models.Summary).values(approved_at=None))
        session.commit()
    pending = generate(tmp_path)

    assert "The CV has no summary: there is none for 'full_stack' in 'en'" in missing
    assert "The CV has no summary: it needs your approval: copilot approve-summary" in pending
    assert summary_line(imported) is None


def test_a_summary_that_the_judge_rejects_is_left_out(
    imported: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    fake.judge = lambda line: "It says too much." if line["section"] == "summary" else None

    output = generate(tmp_path)

    line = summary_line(imported)
    assert line is not None
    assert (line.status, line.attempts, line.position) == (LineStatus.DROPPED, 1, None)
    assert "The CV has no summary: the approved one was dropped" in output
    assert "meaning: It says too much." in output


def test_spanish_uses_only_spanish_variants_and_lists_the_rest(
    imported: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    output = generate(tmp_path, POSTING, "--lang", "es")

    assert "NOT USED, without an approved variant in 'es' (11)" in output
    with Session(imported) as session:
        cv = session.scalars(select(models.CVVersion)).one()
    assert "### Ingeniera Backend Senior, Acme Robotics" in cv.markdown
    assert "Reduje la latencia p95" in cv.markdown
    assert "## Resumen\n\nIngeniera backend con experiencia" in cv.markdown
    assert "## Proyectos\n\n### Trail Alerts (2016 – 2019)" in cv.markdown  # noqa: RUF001
    assert "carriers" not in cv.markdown
    assert cv.base_cv_id is None


def test_nothing_is_stored_when_no_experience_survives(
    imported: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    fake.judge = lambda line: "No." if line["section"] == "experience" else None

    error = fail(tmp_path)

    assert "no line about work experience passed the checks" in error
    assert "meaning: No." in error
    assert count(imported, models.CVVersion) == count(imported, models.Coverage) == 0
    assert list(tmp_path.iterdir()) == []


def test_missing_data_is_reported_before_any_call(
    cli_database: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    assert "there are no contact details" in fail(tmp_path)
    assert runner.invoke(cli.app, ["ingest-facts", str(PROFILE)], input="y\n").exit_code == 0
    assert "there are no approved variants in 'en'" in fail(tmp_path)
    assert fake.calls == []


def test_unknown_posting_is_an_error(cli_database: Engine, tmp_path: Path) -> None:
    assert "there is no posting" in fail(tmp_path, str(uuid4()))
    assert "neither the ID of a posting nor a readable file" in fail(tmp_path, "missing.md")
