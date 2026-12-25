"""`golden-export` and `golden-score` on the CV that `generate` stored, with prepared answers."""

from pathlib import Path

import pytest
from fake_model import FakeModel
from sqlalchemy import Engine
from typer.testing import CliRunner

from copilot import cli
from copilot.pipeline.golden import load_case
from evals.posting_analysis import POSTINGS
from evals.sample import PROFILE

pytestmark = pytest.mark.integration

runner = CliRunner()
POSTING = str(POSTINGS / "backend-engineer.md")


def run(*arguments: str, exit_code: int = 0) -> str:
    result = runner.invoke(cli.app, list(arguments))
    assert result.exit_code == exit_code, result.output
    return result.output


def test_a_stored_cv_becomes_a_golden_case(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    run("generate", POSTING, "--output", str(tmp_path / "cvs"))
    folder = tmp_path / "golden"
    export = (
        "golden-export", POSTING, "--name", "backend",
        "--profile", str(PROFILE), "--folder", str(folder),
    )  # fmt: skip

    run(*export)

    case = load_case(folder / "backend.toml")
    assert "acme-orders-latency" in case.expected
    assert case.requirements
    assert "precision 1.00, recall 1.00" in run("golden-score", "--folder", str(folder))
    assert "exists" in run(*export, exit_code=1)


def test_export_needs_a_generated_cv(
    approved_profile: Engine, fake: FakeModel, tmp_path: Path
) -> None:
    output = run(
        "golden-export", POSTING, "--name", "x", "--profile", str(PROFILE),
        "--folder", str(tmp_path), exit_code=1,
    )  # fmt: skip

    assert "Run generate" in output
