# CV Copilot

Fact-grounded CV tailoring with evaluation. CV Copilot keeps a master profile of verified facts and
adapts a CV to each job posting. Every line must trace back to the facts it came from, and nothing
is invented.

The design, validation rules and milestones are in [docs/spec.md](docs/spec.md).

**Status:** M0 in progress. The database schema exists. The CLI commands are declared, but they are
not implemented yet.

## Development

Requirements: [uv](https://docs.astral.sh/uv/) and Docker with Compose.

```sh
uv sync
cp .env.example .env
docker compose up --detach --wait db
uv run --env-file .env alembic upgrade head
uv run copilot --help
```

Run the same checks as CI:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run --env-file .env pytest
```

Without `COPILOT_DATABASE_URL`, `uv run pytest` skips the integration tests. With it, they create and
drop their own temporary databases and never touch the data in the configured one.

After changing `src/copilot/db/models.py`, generate a migration and review it before committing:

```sh
uv run --env-file .env alembic upgrade head
uv run --env-file .env alembic revision --autogenerate --rev-id 0002 -m "describe the change"
```

Alembic does not detect changes to CHECK constraints or generated columns, so write those by hand. A
test compares the migrated schema with the models and fails if they differ.

`docker compose down` stops the database and keeps its data.

## Personal data

Real personal data stays out of this repository: it belongs in the git-ignored `private/` folder and
in the local database. Demos, tests and evals use a fictional profile.
