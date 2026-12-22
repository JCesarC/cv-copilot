"""Command-line interface (docs/spec.md, section 8).

Commands that are declared but not built yet exit with an error, so a script can never
mistake a placeholder for a successful run.
"""

from enum import StrEnum
from importlib.metadata import version
from typing import Annotated, NoReturn

import typer

app = typer.Typer(
    help="Tailor a CV to a job posting using only verified facts.",
    no_args_is_help=True,
)


class Language(StrEnum):
    EN = "en"
    ES = "es"


def _not_implemented(command: str) -> NoReturn:
    typer.echo(f"copilot {command}: not implemented yet", err=True)
    raise typer.Exit(code=1)


def _print_version(requested: bool) -> None:
    if requested:
        typer.echo(version("cv-copilot"))
        raise typer.Exit


@app.callback()
def main(
    _version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_print_version, is_eager=True, help="Show the version and exit."
        ),
    ] = False,
) -> None:
    """Tailor a CV to a job posting using only verified facts."""


@app.command()
def ingest_facts() -> None:
    """Import facts into the local fact base."""
    _not_implemented("ingest-facts")


@app.command()
def analyze(
    posting: Annotated[str, typer.Argument(help="Job posting to analyze.")],
) -> None:
    """Extract the requirements of a job posting."""
    _not_implemented("analyze")


@app.command()
def generate(
    posting: Annotated[str, typer.Argument(help="Job posting to tailor the CV to.")],
    template: Annotated[str, typer.Option(help="Role template.")] = "backend",
    lang: Annotated[Language, typer.Option(help="Language of the CV.")] = Language.EN,
) -> None:
    """Generate a validated CV draft for a job posting."""
    _not_implemented("generate")


@app.command()
def approve(
    cv_id: Annotated[str, typer.Argument(help="CV version to approve.")],
) -> None:
    """Approve a CV version after reviewing its diff against the base CV."""
    _not_implemented("approve")


@app.command()
def log_application() -> None:
    """Record an application that was sent."""
    _not_implemented("log-application")


if __name__ == "__main__":
    app()
