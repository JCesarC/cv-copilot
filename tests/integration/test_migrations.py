import pytest
from alembic import command
from conftest import alembic_config
from sqlalchemy import Connection, Engine, inspect, text

from copilot.db.models import Base

pytestmark = pytest.mark.integration

# Alembic's own comparison ignores CHECK constraints and generated columns, and most rules of the
# fact base live there. Asking PostgreSQL covers everything.
CATALOG_QUERIES = {
    "columns": """
        SELECT attrelid::regclass::text, attname, format_type(atttypid, atttypmod), attnotnull,
               attgenerated, pg_get_expr(adbin, adrelid)
        FROM pg_attribute
        JOIN pg_class ON pg_class.oid = attrelid
        LEFT JOIN pg_attrdef ON adrelid = attrelid AND adnum = attnum
        WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'
          AND attnum > 0 AND NOT attisdropped
    """,
    "constraints": """
        SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid)
        FROM pg_constraint WHERE connamespace = 'public'::regnamespace
    """,
    "indexes": "SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'",
}


def catalog(connection: Connection) -> dict[str, set[tuple[object, ...]]]:
    return {
        name: {tuple(row) for row in connection.execute(text(query)) if row[0] != "alembic_version"}
        for name, query in CATALOG_QUERIES.items()
    }


def test_migrations_build_the_same_schema_as_the_models(
    migrated_database: Engine, empty_database: Engine
) -> None:
    with empty_database.begin() as connection:
        connection.execute(text("CREATE EXTENSION vector"))
        Base.metadata.create_all(connection)
        from_models = catalog(connection)
    with migrated_database.connect() as connection:
        from_migrations = catalog(connection)

    assert from_migrations["constraints"], "the catalog query found nothing to compare"
    assert from_migrations == from_models


def test_downgrade_removes_every_table_and_upgrade_works_again(empty_database: Engine) -> None:
    with empty_database.begin() as connection:
        config = alembic_config(connection)
        command.upgrade(config, "head")
        command.downgrade(config, "base")
        assert set(inspect(connection).get_table_names()) == {"alembic_version"}

        command.upgrade(config, "head")
        assert "facts" in inspect(connection).get_table_names()
