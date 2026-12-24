import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fake_model import FakeModel
from sqlalchemy import Connection, Engine, create_engine, text, update
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from copilot import cli, spend
from copilot.db import models
from copilot.db.engine import DATABASE_URL_VARIABLE, database_url
from copilot.db.models import EMBEDDING_DIMENSIONS
from copilot.domain import Contact
from copilot.pipeline import generation
from copilot.pipeline.analysis import AnalysisResult
from copilot.render import CVDocument, Template, render_markdown
from evals.posting_analysis import load_cases
from evals.sample import PROFILE

TUNING = "Strong SQL, and experience tuning PostgreSQL in production"
"""The only requirement of the backend posting that `fake` finds support for."""
PYPROJECT = Path(__file__).parents[2] / "pyproject.toml"


@pytest.fixture(autouse=True)
def ledger(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """No test writes in the spend ledger of the person who runs it."""
    path = tmp_path_factory.mktemp("spend") / "spend.jsonl"
    monkeypatch.setattr(spend, "LEDGER", path)
    return path


@contextmanager
def temporary_database() -> Iterator[Engine]:
    """Create an empty database next to the configured one, which may hold real facts."""
    if not os.environ.get(DATABASE_URL_VARIABLE):
        pytest.skip(f"{DATABASE_URL_VARIABLE} is not set")

    name = f"copilot_test_{uuid4().hex}"
    server = create_engine(database_url(), isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    engine = create_engine(database_url().set(database=name))
    try:
        yield engine
    finally:
        engine.dispose()
        with server.connect() as connection:
            connection.execute(text(f"DROP DATABASE {name}"))
        server.dispose()


def alembic_config(connection: Connection) -> Config:
    config = Config(toml_file=PYPROJECT)
    config.attributes["connection"] = connection
    return config


@pytest.fixture
def empty_database() -> Iterator[Engine]:
    with temporary_database() as engine:
        yield engine


@pytest.fixture(scope="session")
def migrated_database() -> Iterator[Engine]:
    with temporary_database() as engine:
        with engine.begin() as connection:
            command.upgrade(alembic_config(connection), "head")
        yield engine


@pytest.fixture
def session(migrated_database: Engine) -> Iterator[Session]:
    """A session on the migrated schema. Everything it writes is rolled back."""
    with Session(migrated_database) as session:
        yield session
        session.rollback()


@pytest.fixture
def cli_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    """A migrated database that the CLI connects to, for tests of commands that commit."""
    with temporary_database() as engine:
        with engine.begin() as connection:
            command.upgrade(alembic_config(connection), "head")
        url = engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
        monkeypatch.setenv(DATABASE_URL_VARIABLE, url)
        yield engine


class SameEmbedder:
    """Every text is equally close, so only the words decide."""

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0, *[0.0] * (EMBEDDING_DIMENSIONS - 1)] for _ in texts]

    embed_queries = embed_documents


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeModel:
    """The commands of the CLI with prepared answers instead of the models."""
    case = next(case for case in load_cases() if case.posting == "backend-engineer.md")
    fake = FakeModel(support={TUNING: ("Reduced the p95 latency",)})
    client = fake.server().client()
    monkeypatch.setattr(cli, "create_client", lambda: client)
    monkeypatch.setattr(cli, "LocalEmbedder", SameEmbedder)
    monkeypatch.setattr(
        cli, "analyze_posting", lambda client, text: AnalysisResult(case.expected, ())
    )
    return fake


@pytest.fixture
def no_room(monkeypatch: pytest.MonkeyPatch) -> None:
    """A page that nothing fits in, so that the lines are drafted and every cut is kept."""

    def count_pages(document: CVDocument, contact: Contact, template: Template) -> int:
        return len(render_markdown(document, contact))

    monkeypatch.setattr(generation, "count_pages", count_pages)


@pytest.fixture
def approved_profile(cli_database: Engine) -> Engine:
    """The fictional profile, with every variant approved."""
    assert CliRunner().invoke(cli.app, ["ingest-facts", str(PROFILE)], input="y\n").exit_code == 0
    with Session(cli_database) as session:
        session.execute(update(models.FactVariant).values(approved_at=datetime.now(UTC)))
        session.execute(update(models.RoleText).values(approved_at=datetime.now(UTC)))
        session.commit()
    return cli_database
