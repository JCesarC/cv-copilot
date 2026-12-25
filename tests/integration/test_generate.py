"""`copilot generate` from end to end, with prepared answers instead of the models."""

from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from conftest import TUNING
from fake_model import FakeModel
from pypdf import PdfReader
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from copilot import cli
from copilot.db import models
from copilot.domain import CoverageStatus, CVStatus, LineRule, LineStatus
from copilot.pipeline import selection
from evals.posting_analysis import POSTINGS
from evals.sample import PROFILE

pytestmark = pytest.mark.integration

runner = CliRunner()
POSTING = str(POSTINGS / "backend-engineer.md")
CONTACT = ("Ada Example", "ada@example.com", "+1 555 0100", "Springfield")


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


def test_a_posting_becomes_a_stored_cv(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    output = generate(tmp_path / "cvs")

    with Session(approved_profile) as session:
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
            if line.section != "skills":
                assert line.text in cv.markdown
        # The stored line is one list, and the CV prints it in groups.
        assert "**Languages:** Python\n" in cv.markdown
        assert "**AI:** pgvector\n" in cv.markdown
        assert "400,000 messages a day" in text
    assert str(cv.id) in output
    assert "NOT USED" not in output
    assert "LEFT OUT" not in output


def test_a_fact_over_the_limits_is_listed(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(selection, "MAX_PROJECTS", 0)

    output = generate(tmp_path)

    assert "LEFT OUT, because other lines add more (1)" in output
    assert "25 hiking trails (Trail Alerts)" in output


def test_coverage_is_stored_and_shown(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    output = generate(tmp_path)

    assert "COVERAGE (1 covered, 0 partial, 6 gap)" in output
    assert f"[covered] {TUNING} (must)" in output
    with Session(approved_profile) as session:
        assert session.scalars(select(func.count()).select_from(models.Coverage)).one() == 7
        supported = session.scalars(
            select(models.Coverage).where(models.Coverage.status == CoverageStatus.COVERED)
        ).one()
        fact = session.scalars(select(models.CoverageFact)).one()
        assert fact.requirement_id == supported.requirement_id
        assert fact.score > 0


def test_contact_details_never_reach_the_model(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    generate(tmp_path)

    # Coverage and judge: with room in the page, nothing is drafted.
    assert len(fake.calls) == 2
    for value in CONTACT:
        assert value not in str(fake.calls)


def test_generating_again_replaces_the_coverage_and_keeps_both_cvs(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    generate(tmp_path)
    with Session(approved_profile) as session:
        posting_id = str(session.scalars(select(models.Posting.id)).one())
    fake.support = {}

    output = generate(tmp_path, posting_id)

    assert "0 covered" in output
    assert count(approved_profile, models.Coverage) == 7
    assert count(approved_profile, models.CoverageFact) == 0
    assert count(approved_profile, models.CVVersion) == 2
    assert count(approved_profile, models.Posting) == 1
    assert len(list(tmp_path.glob("*.pdf"))) == 2


def test_a_cv_with_room_keeps_every_approved_text(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    fake.draft = lambda line: line["approved_text"].replace("Reduced CI time", "CI time")

    output = generate(tmp_path)

    assert "REWRITTEN" not in output
    assert [name for name, _ in fake.calls] == ["coverage", "judge"]


def test_dropped_and_rewritten_lines_are_shown_and_stored(
    approved_profile: Engine, fake: FakeModel, no_room: None, tmp_path: Path
) -> None:
    fake.judge = lambda line: "It says too much." if "carriers" in line["text"] else None
    fake.draft = lambda line: line["approved_text"].replace("Reduced CI time", "CI time")

    output = generate(tmp_path)

    assert "REWRITTEN, compared with the text you approved (1)" in output
    assert "+ CI time from 25 to 8 minutes" in output
    assert "your text would have made the CV a page longer" in output
    assert "DROPPED, because every draft failed the checks (1)" in output
    assert "meaning: It says too much." in output
    with Session(approved_profile) as session:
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
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    output = generate(tmp_path)

    line = summary_line(approved_profile)
    assert line is not None
    assert (line.position, line.status, len(line.fact_ids)) == (2, LineStatus.ACCEPTED, 2)
    assert line.text.startswith("Backend engineer with production experience")
    with Session(approved_profile) as session:
        markdown = session.scalars(select(models.CVVersion.markdown)).one()
    assert f"## Summary\n\n{line.text}\n\n## Skills" in markdown
    assert "ROLE backend (choose another with --role)" in output
    assert "The CV opens with the summary that you approved" in output


def test_another_role_can_be_chosen(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    output = generate(tmp_path, POSTING, "--role", "cloud")

    line = summary_line(approved_profile)
    assert line is not None
    assert line.text.startswith("Engineer with cloud migration experience")
    assert "ROLE cloud" in output


def test_a_role_without_an_approved_summary_is_reported(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    missing = generate(tmp_path, POSTING, "--role", "full_stack")
    with Session(approved_profile) as session:
        session.execute(update(models.RoleText).values(approved_at=None))
        session.commit()
    pending = generate(tmp_path)

    assert "The CV has no summary: there is none for 'full_stack' in 'en'" in missing
    assert "The CV has no summary: it needs your approval: copilot approve-summary" in pending
    assert summary_line(approved_profile) is None


def test_the_headline_of_the_role_goes_under_the_name(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    output = generate(tmp_path)

    with Session(approved_profile) as session:
        markdown = session.scalars(select(models.CVVersion.markdown)).one()
    assert markdown.startswith("# Ada Example\n\nBackend Engineer\n\nada@example.com")
    assert "The CV shows the headline that you approved" in output


def test_a_role_without_an_approved_headline_is_reported(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    missing = generate(tmp_path, POSTING, "--role", "full_stack")
    with Session(approved_profile) as session:
        session.execute(update(models.RoleText).values(approved_at=None))
        session.commit()
    pending = generate(tmp_path)

    assert "The CV has no headline: there is none for 'full_stack' in 'en'" in missing
    assert "The CV has no headline: it needs your approval: copilot approve-headline" in pending


def test_a_summary_that_the_judge_rejects_is_left_out(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    fake.judge = lambda line: "It says too much." if line["section"] == "summary" else None

    output = generate(tmp_path)

    line = summary_line(approved_profile)
    assert line is not None
    assert (line.status, line.attempts, line.position) == (LineStatus.DROPPED, 1, None)
    assert "The CV has no summary: the approved one was dropped" in output
    assert "meaning: It says too much." in output


def test_spanish_uses_only_spanish_variants_and_lists_the_rest(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    output = generate(tmp_path, POSTING, "--lang", "es")

    assert "NOT USED, without an approved variant in 'es' (11)" in output
    with Session(approved_profile) as session:
        cv = session.scalars(select(models.CVVersion)).one()
    assert "### Ingeniera Backend Senior, Acme Robotics" in cv.markdown
    assert "Reduje la latencia p95" in cv.markdown
    assert "## Resumen\n\nIngeniera backend con experiencia" in cv.markdown
    assert "## Proyectos\n\n### Trail Alerts (2016 – 2019)" in cv.markdown  # noqa: RUF001
    assert "carriers" not in cv.markdown
    assert cv.base_cv_id is None


def test_nothing_is_stored_when_no_experience_survives(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    fake.judge = lambda line: "No." if line["section"] == "experience" else None

    error = fail(tmp_path)

    assert "no line about work experience passed the checks" in error
    assert "meaning: No." in error
    assert (
        count(approved_profile, models.CVVersion) == count(approved_profile, models.Coverage) == 0
    )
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
