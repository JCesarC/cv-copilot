"""Database connection settings."""

import os

from sqlalchemy import URL, Engine, create_engine, make_url

DATABASE_URL_VARIABLE = "COPILOT_DATABASE_URL"


def database_url() -> URL:
    """Read the connection URL, which has no driver name so that other clients can use it too."""
    value = os.environ.get(DATABASE_URL_VARIABLE)
    if not value:
        raise RuntimeError(f"{DATABASE_URL_VARIABLE} is not set (see .env.example)")
    return make_url(value).set(drivername="postgresql+psycopg")


def create_database_engine() -> Engine:
    return create_engine(database_url())
