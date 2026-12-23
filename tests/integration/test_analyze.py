"""`copilot analyze` from end to end, with a prepared answer instead of the model."""

from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from copilot import cli
from copilot.db import models
from copilot.domain import PostingAnalysis
from copilot.llm import LLMError
from copilot.pipeline.analysis import AnalysisResult
from evals.posting_analysis import POSTINGS, load_cases

pytestmark = pytest.mark.integration

runner = CliRunner()
CASE = next(case for case in load_cases() if case.posting == "backend-engineer.md")


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Texts that were sent to the model."""
    texts: list[str] = []

    def analyze(client: object, text: str) -> AnalysisResult:
        texts.append(text)
        return AnalysisResult(CASE.expected, discarded=("technology: Rust",))

    monkeypatch.setattr(cli, "create_client", lambda: None)
    monkeypatch.setattr(cli, "analyze_posting", analyze)
    return texts


def count_postings(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalars(select(func.count()).select_from(models.Posting)).one()


def test_requirements_are_stored_and_shown(cli_database: Engine, calls: list[str]) -> None:
    result = runner.invoke(cli.app, ["analyze", str(POSTINGS / CASE.posting)])

    assert result.exit_code == 0, result.output
    assert "MUST (4)" in result.output
    assert "NICE TO HAVE (3)" in result.output
    assert "- Kafka  [Kafka]" in result.output
    assert "technology: Rust" in result.output
    with Session(cli_database) as session:
        posting = session.scalars(select(models.Posting)).one()
        assert str(posting.id) in result.output
        assert posting.raw_text == CASE.text == calls[0]
        stored = PostingAnalysis.model_validate(
            {
                "company": posting.company,
                "title": posting.title,
                "seniority": posting.seniority,
                "location": posting.location,
                "requirements": [
                    {"kind": row.kind, "text": row.text, "technologies": row.technologies}
                    for row in posting.requirements
                ],
            }
        )
    assert set(stored.requirements) == set(CASE.expected.requirements)
    assert stored.title == CASE.title


def test_requirements_are_shown_in_the_order_of_the_posting(
    cli_database: Engine, calls: list[str]
) -> None:
    output = runner.invoke(cli.app, ["analyze", str(POSTINGS / CASE.posting)]).output

    positions = [output.index(requirement.text) for requirement in CASE.requirements]
    assert positions == sorted(positions)


def test_same_text_is_not_sent_again_unless_asked(cli_database: Engine, calls: list[str]) -> None:
    first = runner.invoke(cli.app, ["analyze", "-"], input=f"{CASE.text}\n\n")
    second = runner.invoke(cli.app, ["analyze", str(POSTINGS / CASE.posting)])

    assert first.exit_code == second.exit_code == 0
    assert "Already analyzed" in second.output
    assert len(calls) == count_postings(cli_database) == 1

    assert runner.invoke(cli.app, ["analyze", "-", "--again"], input=CASE.text).exit_code == 0
    assert len(calls) == count_postings(cli_database) == 2


def test_nothing_is_stored_when_the_model_fails(
    cli_database: Engine, calls: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(client: object, text: str) -> AnalysisResult:
        raise LLMError("the model did not finish its answer: refusal")

    monkeypatch.setattr(cli, "analyze_posting", fail)
    posting = tmp_path / "posting.txt"
    posting.write_text("Engineer")

    result = runner.invoke(cli.app, ["analyze", str(posting)])

    assert result.exit_code == 1
    assert "refusal" in result.stderr
    assert count_postings(cli_database) == 0


def test_empty_posting_is_an_error() -> None:
    result = runner.invoke(cli.app, ["analyze", "-"], input=" \n")

    assert result.exit_code == 1
    assert "the posting is empty" in result.stderr
