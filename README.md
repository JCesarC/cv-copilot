# CV Copilot

Fact-grounded CV tailoring with evaluation. CV Copilot keeps a master profile of verified facts and
adapts a CV to each job posting. Every line must trace back to the facts it came from, and nothing
is invented.

The design, validation rules and milestones are in [docs/spec.md](docs/spec.md).

**Status:** M0 in progress. Facts can be imported, their variants and summaries approved, and a posting turned into
a CV draft in PDF and Markdown. `approve` and `log-application` are declared, but they are not
implemented yet.

## Development

Requirements: [uv](https://docs.astral.sh/uv/) and Docker with Compose.

```sh
uv sync
cp .env.example .env
docker compose up --detach --wait db
uv run --env-file .env alembic upgrade head
uv run copilot --help
```

Import the fictional profile. The command shows every record and saves nothing until you confirm:

```sh
uv run --env-file .env copilot ingest-facts data/sample/profile.toml
```

[data/sample/profile.toml](data/sample/profile.toml) documents the format. Import a file again after
editing it: edited facts are updated, and the rest are not duplicated.

The import ends with the variants that need your approval. Each one is checked against its fact
first, and only shown to you if its numbers, names and dates are supported:

```sh
uv run --env-file .env copilot approve-variant <variant_id>
```

It also ends with the summaries that need your approval. A summary is the opening of the CV for one
role, in your own words, and it names the facts that support it. Each one is checked against all of
them:

```sh
uv run --env-file .env copilot approve-summary <summary_id>
```

Extract the requirements of a posting. This calls the Anthropic API, so it needs credentials:

```sh
ant auth login   # or set ANTHROPIC_API_KEY in .env, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
uv run --env-file .env copilot analyze data/sample/postings/backend-engineer.md
pbpaste | uv run --env-file .env copilot analyze -
```

It stores the posting with its requirements and shows its ID. Every requirement is an excerpt of the
posting; anything the posting does not say is discarded and listed.

Generate a CV for that posting, from its ID or from the file:

```sh
uv run --env-file .env copilot generate data/sample/postings/backend-engineer.md
```

It needs approved variants in the language of the CV (`--lang`, English by default). The first run
downloads the embedding model (1.1 GB).

The CV opens with your approved summary for the role that the title of the posting names: `backend`,
`cloud`, `ai`, `full_stack` or, for any other title, `software`. Choose another with `--role`. If
there is no approved one, the CV has no summary. The result shows:

- how well the facts cover each requirement,
- the role, and whether the CV has a summary,
- the lines that differ from the text you approved,
- the lines that were dropped, and why,
- the facts that have no approved variant in that language.

The PDF and the Markdown go to `private/cvs`, which Git ignores. They contain your contact details, so
if you choose another folder with `--output`, keep it out of the repository.

Run the same checks as CI:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run --env-file .env pytest
```

Without `COPILOT_DATABASE_URL`, `uv run pytest` skips the integration tests. With it, they create and
drop their own temporary databases and never touch the data in the configured one.

Tests replace the embedding model, so they need no download. To check the search with the real one,
which downloads 1.1 GB the first time and works offline afterwards:

```sh
COPILOT_MODEL_TESTS=1 uv run --env-file .env pytest -m model
```

The model is kept in `~/.cache/cv-copilot/models`. Set `FASTEMBED_CACHE_PATH` to use another folder.
On macOS it needs Apple silicon and macOS 14 or later.

Run the evals. They compare the analysis of the fictional postings with the expected one, check that
a project does not pass for work experience, measure the judge against hand-labeled lines, and run
the pipeline on one posting. They call the real model and cost well under a dollar:

```sh
uv run --env-file .env python -m evals
```

CI runs them on pull requests that change the code, the evals or the sample data. It needs the
`ANTHROPIC_API_KEY` repository secret.

After changing `src/copilot/db/models.py`, generate a migration and review it before committing:

```sh
uv run --env-file .env alembic upgrade head
uv run --env-file .env alembic revision --autogenerate --rev-id 0004 -m "describe the change"
```

Alembic does not detect changes to CHECK constraints or generated columns, so write those by hand. A
test compares the migrated schema with the models and fails if they differ.

`docker compose down` stops the database and keeps its data.

## Personal data

Real personal data stays out of this repository: it belongs in the git-ignored `private/` folder and
in the local database. To use your own, write `private/profile.toml` in the same format, with your
base CV in Markdown next to it. Demos, tests and evals use the fictional profile in `data/sample/`.
