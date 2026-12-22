# CV Copilot

Fact-grounded CV tailoring with evaluation. CV Copilot keeps a master profile of verified facts and
adapts a CV to each job posting. Every line must trace back to the facts it came from, and nothing
is invented.

The design, validation rules and milestones are in [docs/spec.md](docs/spec.md).

**Status:** M0 in progress. The CLI commands are declared, but they are not implemented yet.

## Development

Requirements: [uv](https://docs.astral.sh/uv/) and Docker with Compose.

```sh
uv sync
cp .env.example .env
docker compose up --detach --wait db
uv run copilot --help
```

Run the same checks as CI:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run --env-file .env pytest
```

Without `COPILOT_DATABASE_URL`, `uv run pytest` skips the integration tests.

`docker compose down` stops the database and keeps its data.

## Personal data

Real personal data stays out of this repository: it belongs in the git-ignored `private/` folder and
in the local database. Demos, tests and evals use a fictional profile.
