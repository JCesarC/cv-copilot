"""Recording a run as an example, with prepared answers instead of the models."""

import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from conftest import SameEmbedder
from fake_model import FakeModel, Line
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from test_graph import APPROVED, model, rewrite

from copilot import spend
from copilot.db import models
from copilot.demo import record as recording
from copilot.demo.example import Example
from copilot.demo.profiles import DemoProfile
from copilot.demo.record import RecordingRefused, record
from copilot.pipeline.analysis import AnalysisResult
from evals.posting_analysis import load_cases

pytestmark = pytest.mark.integration

NOW = datetime(2026, 1, 15, tzinfo=UTC)
POSTING = Path("data/sample/postings/backend-engineer.md")
ID = "senior-backend--backend-engineer"


@pytest.fixture
def analyzed(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The texts that were sent to the analysis, which gives a prepared answer."""
    case = next(case for case in load_cases() if case.posting == "backend-engineer.md")
    texts: list[str] = []

    def analyze(client: object, text: str) -> AnalysisResult:
        texts.append(text)
        return AnalysisResult(case.expected, ())

    monkeypatch.setattr(recording, "analyze_posting", analyze)
    return texts


def save(
    engine: Engine,
    fake: FakeModel,
    site: Path,
    *,
    posting: Path = POSTING,
    clock: Callable[[], float] = lambda: 0.0,
) -> Path:
    """Record, and commit as the command does."""
    with Session(engine) as session:
        path = record(
            session,
            fake.server().client(),
            SameEmbedder(),
            profile=DemoProfile.SENIOR_BACKEND,
            posting=posting,
            site=site,
            commit="abc1234",
            now=NOW,
            clock=clock,
        )
        session.commit()
    return path


def files(site: Path) -> list[Path]:
    return sorted(path for path in site.rglob("*") if path.is_file())


def refused_before_any_call(
    engine: Engine, analyzed: list[str], site: Path, *, match: str, posting: Path = POSTING
) -> None:
    fake = model()
    with pytest.raises(RecordingRefused, match=match):
        save(engine, fake, site, posting=posting)
    assert fake.calls == []
    assert analyzed == []
    assert files(site) == []


def repository(folder: Path) -> Path:
    """A Git repository with one committed file in data/. Returns that file."""
    file = folder / "data/facts.toml"
    file.parent.mkdir(parents=True)
    file.write_text("one\n", encoding="utf-8")
    author = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    for command in (
        ["init", "--quiet"],
        ["add", "data"],
        [*author, "commit", "-qm", "First"],
    ):
        subprocess.run(["git", *command], cwd=folder, check=True)
    return file


def test_a_run_is_saved_as_json_and_its_pdfs(
    approved_profile: Engine, analyzed: list[str], tmp_path: Path
) -> None:
    path = save(approved_profile, model(), tmp_path)

    folder = tmp_path / "public/examples" / ID
    assert path == tmp_path / "content/examples" / f"{ID}.json"
    pdfs = sorted(folder.iterdir())
    assert files(tmp_path) == [path, *pdfs]
    assert len(pdfs) == 30
    for pdf in pdfs:
        assert pdf.read_bytes().startswith(b"%PDF")
    text = path.read_text(encoding="utf-8")
    assert text.endswith("}\n")
    example = Example.model_validate_json(text)
    assert len(example.requirements) == 7
    assert example.run.commit == "abc1234"
    assert example.run.recorded_at == NOW
    assert analyzed == [POSTING.read_text(encoding="utf-8").strip()]


def test_the_cv_has_the_date_of_the_run_and_not_of_the_database(
    approved_profile: Engine, analyzed: list[str], tmp_path: Path
) -> None:
    save(approved_profile, model(), tmp_path)

    with Session(approved_profile) as session:
        assert session.scalars(select(models.CVVersion)).one().created_at == NOW


def test_a_posting_outside_the_samples_is_refused(
    approved_profile: Engine, analyzed: list[str], tmp_path: Path
) -> None:
    refused_before_any_call(
        approved_profile, analyzed, tmp_path, match="must be inside", posting=Path("/tmp/x.md")
    )


def test_the_seconds_go_from_the_analysis_to_the_finished_cv(
    approved_profile: Engine, analyzed: list[str], tmp_path: Path
) -> None:
    path = save(approved_profile, model(), tmp_path, clock=iter([10.0, 57.6]).__next__)

    example = Example.model_validate_json(path.read_text(encoding="utf-8"))
    assert example.run.seconds == 48


def test_an_example_that_exists_is_not_recorded_again(
    approved_profile: Engine, analyzed: list[str], tmp_path: Path
) -> None:
    fake = model()
    save(approved_profile, fake, tmp_path)

    calls = len(fake.calls)
    saved = [path.read_bytes() for path in files(tmp_path)]

    with pytest.raises(RecordingRefused, match="already exists"):
        save(approved_profile, fake, tmp_path)

    assert len(fake.calls) == calls
    assert len(analyzed) == 1
    assert [path.read_bytes() for path in files(tmp_path)] == saved


def test_the_database_of_another_person_is_refused(
    cli_database: Engine, analyzed: list[str], tmp_path: Path
) -> None:
    with Session(cli_database) as session:
        session.add(models.Profile(full_name="Other Person", email="other@example.com"))
        session.commit()

    refused_before_any_call(
        cli_database, analyzed, tmp_path, match="not the database of senior-backend"
    )


def test_an_empty_database_is_refused(
    cli_database: Engine, analyzed: list[str], tmp_path: Path
) -> None:
    refused_before_any_call(
        cli_database, analyzed, tmp_path, match="copilot.demo.seed senior-backend"
    )


def test_the_economy_mode_is_refused(
    approved_profile: Engine,
    analyzed: list[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("COPILOT_MODELS", "economy")
    refused_before_any_call(approved_profile, analyzed, tmp_path, match="unset COPILOT_MODELS")


def test_a_line_that_fails_the_second_check_is_not_saved(
    approved_profile: Engine, analyzed: list[str], tmp_path: Path
) -> None:
    shorter = "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day."
    judged = 0

    def judge(line: Line) -> str | None:
        nonlocal judged
        if line["text"] == APPROVED:
            return "Unclear."
        if line["text"] == shorter:
            judged += 1
            return None if judged == 1 else "Changed."
        return None

    with pytest.raises(RecordingRefused, match="meaning: Changed"):
        save(approved_profile, model(draft=rewrite(shorter), judge=judge), tmp_path)
    assert judged == 2
    assert files(tmp_path) == []


def test_the_command_refuses_changes_without_a_commit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    repository(tmp_path).write_text("two\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    def connect() -> Engine:
        pytest.fail("it connected to the database")

    monkeypatch.setattr(recording, "create_database_engine", connect)
    with pytest.raises(SystemExit, match=r"data/facts.toml") as error:
        recording.main(["senior-backend", str(POSTING)])
    # A SystemExit raised with text ends with exit code 1.
    assert isinstance(error.value.code, str)


def test_the_command_saves_the_run_and_prints_a_summary(
    approved_profile: Engine,
    analyzed: list[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = model().server().client()

    def fake_git(*command: str) -> str:
        return "" if command[0] == "status" else "abc1234\n"

    monkeypatch.setattr(recording, "_git", fake_git)
    monkeypatch.setattr(recording, "create_client", lambda: client)
    monkeypatch.setattr(recording, "LocalEmbedder", SameEmbedder)
    monkeypatch.setattr(recording, "SITE", tmp_path / "web")
    monkeypatch.setattr(spend, "LEDGER", tmp_path / "spend.jsonl")

    recording.main(["senior-backend", str(POSTING)])

    path = tmp_path / "web/content/examples" / f"{ID}.json"
    example = Example.model_validate_json(path.read_text(encoding="utf-8"))
    assert example.run.commit == "abc1234"

    printed = capsys.readouterr().out.splitlines()
    assert printed[0] == f"Example: {ID}"
    assert printed[2:4] == ["Rejected texts: 0", "Dropped lines: 0"]
    assert str(path) in printed[4]

    calls = spend.read_ledger(tmp_path / "spend.jsonl")
    assert {call.command for call in calls} == {"demo-record"}
