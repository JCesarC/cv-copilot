from pathlib import Path

import pytest
from anthropic_stub import StubServer
from pydantic import BaseModel
from typer.testing import CliRunner

from copilot import spend
from copilot.cli import app
from copilot.llm import MODEL, generate

runner = CliRunner()


class Answer(BaseModel):
    word: str


@pytest.fixture(autouse=True)
def ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "private" / "spend.jsonl"
    monkeypatch.setattr(spend, "LEDGER", path)
    return path


def ask() -> None:
    client = StubServer(answer={"word": "yes"}).client()
    generate(client, system="Rules", prompt="Question", output=Answer)


def test_every_call_is_written_with_its_command_and_price(ledger: Path) -> None:
    stop = spend.record("generate")
    ask()
    ask()
    stop()
    ask()  # Not recorded any more.

    calls = spend.read_ledger(ledger)
    assert [(call.command, call.model) for call in calls] == [("generate", MODEL)] * 2
    assert calls[0].usd == spend.price(MODEL, 1, 1)
    assert "Rules" not in ledger.read_text(encoding="utf-8")


def test_a_ledger_that_cannot_be_written_does_not_lose_the_answer(ledger: Path) -> None:
    ledger.parent.parent.joinpath("private").write_text("a file, not a folder", encoding="utf-8")
    stop = spend.record("generate")

    ask()

    stop()


def test_a_model_without_a_price_has_none() -> None:
    assert spend.price("claude-unknown", 1, 1) is None


def test_spend_adds_up_the_ledger(ledger: Path) -> None:
    stop = spend.record("analyze")
    ask()
    ask()
    stop()

    result = runner.invoke(app, ["spend"])

    assert result.exit_code == 0
    assert "analyze" in result.output
    assert result.output.splitlines()[-1].split()[:4] == ["TOTAL", "2", "2", "2"]


def test_spend_without_calls(ledger: Path) -> None:
    result = runner.invoke(app, ["spend"])

    assert result.output == "No model calls recorded yet.\n"


def test_spend_names_a_broken_line(ledger: Path) -> None:
    ledger.parent.mkdir(parents=True)
    ledger.write_text("not a call\n", encoding="utf-8")

    with pytest.raises(ValueError, match="line 1"):
        spend.read_ledger(ledger)
    assert runner.invoke(app, ["spend"]).exit_code == 1
