"""Alembic entry point. Run it with `uv run --env-file .env alembic upgrade head`."""

from typing import Any, Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext
from sqlalchemy import Connection

from copilot.db.engine import create_database_engine, database_url
from copilot.db.models import Base
from copilot.db.types import PydanticJSONB


def render_item(type_: str, obj: Any, autogen_context: AutogenContext) -> str | Literal[False]:
    """Write database types in new migrations, so old ones never import application code."""
    if type_ == "type" and isinstance(obj, PydanticJSONB):
        autogen_context.imports.add("from sqlalchemy.dialects import postgresql")
        return "postgresql.JSONB()"
    if type_ == "type" and type(obj).__module__.startswith("pgvector."):
        autogen_context.imports.add("from pgvector.sqlalchemy import VECTOR")
        return repr(obj)
    return False


def migrate(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, render_item=render_item)
    with context.begin_transaction():
        context.run_migrations()


# Tests pass their own connection, so they never touch the configured database.
provided_connection: Connection | None = context.config.attributes.get("connection")

if context.is_offline_mode():
    context.configure(url=database_url(), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
elif provided_connection is not None:
    migrate(provided_connection)
else:
    with create_database_engine().connect() as new_connection:
        migrate(new_connection)
