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
        ["approve", "cv-id"],
        ["log-application"],
    ],
    ids=lambda args: args[0],
)
def test_spec_command_exists_and_fails_until_implemented(args: list[str]) -> None:
    result = runner.invoke(app, args)

    assert result.exit_code == 1
    assert f"copilot {args[0]}: not implemented yet" in result.stderr


@pytest.mark.parametrize("option", [["--lang", "fr"], ["--template", "designer"]])
def test_generate_rejects_unsupported_options(option: list[str]) -> None:
    result = runner.invoke(app, ["generate", "posting", *option])

    assert result.exit_code == 2
