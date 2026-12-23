import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.orm import Session

from copilot.db.engine import DATABASE_URL_VARIABLE, database_url

PYPROJECT = Path(__file__).parents[2] / "pyproject.toml"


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
