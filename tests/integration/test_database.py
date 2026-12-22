import os

import psycopg
import pytest

DATABASE_URL = os.environ.get("COPILOT_DATABASE_URL")

pytestmark = [
    pytest.mark.integration,
    # Only a missing URL skips. A configured but broken database must fail.
    pytest.mark.skipif(not DATABASE_URL, reason="COPILOT_DATABASE_URL is not set"),
]


def test_postgres_16_supports_vector_similarity() -> None:
    assert DATABASE_URL is not None
    with psycopg.connect(DATABASE_URL, connect_timeout=5) as connection:
        assert connection.info.server_version // 10_000 == 16

        connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
        row = connection.execute("SELECT '[1,0]'::vector <=> '[0,1]'::vector").fetchone()
        # Leave the database untouched: creating the extension belongs to the migrations.
        connection.rollback()

    assert row == (1.0,)
