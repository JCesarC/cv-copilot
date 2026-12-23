from importlib.metadata import version

import pytest
from typer.testing import CliRunner

from copilot.cli import app

runner = CliRunner()


def test_version_matches_package_metadata() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.output.strip() == version("cv-copilot")


@pytest.mark.parametrize(
    "args",
    [
        ["approve-variant", "00000000-0000-0000-0000-000000000000"],
        ["analyze", "posting"],
        ["generate", "posting", "--template", "backend", "--lang", "en"],
        ["approve", "cv-id"],
        ["log-application"],
    ],
    ids=lambda args: args[0],
)
def test_spec_command_exists_and_fails_until_implemented(args: list[str]) -> None:
    result = runner.invoke(app, args)

    assert result.exit_code == 1
    assert f"copilot {args[0]}: not implemented yet" in result.stderr


def test_generate_rejects_unsupported_language() -> None:
    result = runner.invoke(app, ["generate", "posting", "--lang", "fr"])

    assert result.exit_code == 2
