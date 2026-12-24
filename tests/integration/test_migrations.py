import pytest
from alembic import command
from conftest import alembic_config
from sqlalchemy import Connection, Engine, inspect, text
from sqlalchemy.exc import IntegrityError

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


def test_projects_can_be_added_to_a_database_in_use_and_are_not_lost(
    empty_database: Engine,
) -> None:
    insert = text(
        "INSERT INTO facts (kind, language, title, start_date, date_precision, summary, source)"
        " VALUES (:kind, 'en', 'Title', '2022-01-01', 'year', 'Summary', 'import')"
    )
    with empty_database.begin() as connection:
        config = alembic_config(connection)
        command.upgrade(config, "0001")
        connection.execute(insert, {"kind": "achievement"})

        command.upgrade(config, "0002")
        connection.execute(insert, {"kind": "project"})

        # The previous schema has no place for the project, so going back stops instead.
        with pytest.raises(IntegrityError, match="ck_facts_kind"), connection.begin_nested():
            command.downgrade(config, "0001")
        assert connection.scalar(text("SELECT count(*) FROM facts")) == 2


def test_summaries_keep_their_approval_when_headlines_arrive(empty_database: Engine) -> None:
    with empty_database.begin() as connection:
        config = alembic_config(connection)
        command.upgrade(config, "0003")
        connection.execute(
            text(
                "INSERT INTO facts (id, kind, language, title, start_date, date_precision,"
                " summary, source) VALUES ('00000000-0000-0000-0000-000000000001', 'project',"
                " 'en', 'Title', '2022-01-01', 'year', 'Summary', 'import')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO summaries (id, role, language, text, approved_at) VALUES"
                " ('00000000-0000-0000-0000-000000000002', 'backend', 'en', 'Text', now())"
            )
        )
        connection.execute(
            text(
                "INSERT INTO summary_facts VALUES ('00000000-0000-0000-0000-000000000002',"
                " '00000000-0000-0000-0000-000000000001')"
            )
        )

        stored = (
            "SELECT text, approved_at IS NOT NULL, fact_id::text FROM {texts}"
            " JOIN {links} ON {links}.{key} = {texts}.id"
        )
        expected = [("Text", True, "00000000-0000-0000-0000-000000000001")]
        command.upgrade(config, "0004")
        upgraded = stored.format(texts="role_texts", links="role_text_facts", key="role_text_id")
        assert connection.execute(text(upgraded)).all() == expected

        command.downgrade(config, "0003")
        downgraded = stored.format(texts="summaries", links="summary_facts", key="summary_id")
        assert connection.execute(text(downgraded)).all() == expected
