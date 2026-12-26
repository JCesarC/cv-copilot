# CV Copilot

Fact-grounded CV tailoring with evaluation. CV Copilot keeps a master profile of verified facts and
adapts a CV to each job posting. Every line must trace back to the facts it came from, and nothing
is invented.

The design, validation rules and milestones are in [docs/spec.md](docs/spec.md).

**Status:** every command of M0 works: import facts, approve their texts, turn a posting into a CV
in PDF and Markdown, approve it against your base CV and log the application. From M1, an MCP client
such as Claude can do the same, except approving.

## Development

Requirements: [uv](https://docs.astral.sh/uv/) and Docker with Compose.

```sh
uv sync
cp .env.example .env
docker compose up --detach --wait db
uv run --env-file .env alembic upgrade head
uv run copilot --help
```

After that first time, one command is enough, for example after a restart or a `git pull`. It starts
Docker on macOS if it is closed, starts the database and applies pending migrations:

```sh
make up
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

It also ends with the headlines and summaries that need your approval. A headline is what you do,
printed under your name ("Backend Engineer"), and a summary is the opening of the CV. You write one of
each for every role in your own words, and they name the facts that support them. Each one is checked
against all of them:

```sh
uv run --env-file .env copilot approve-headline <headline_id>
uv run --env-file .env copilot approve-summary <summary_id>
```

Extract the requirements of a posting. This calls the Anthropic API, so it needs credentials:

```sh
ant auth login   # or set ANTHROPIC_API_KEY in .env, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
uv run --env-file .env copilot analyze data/sample/postings/backend-engineer.md
pbpaste | uv run --env-file .env copilot analyze -
uv run --env-file .env copilot analyze "<link of the posting>"
```

A link works for Greenhouse (`job-boards.greenhouse.io`), Lever (`jobs.lever.co`) and Ashby
(`jobs.ashbyhq.com`), which publish their postings through a public API. For any other site, paste
the text. A link that was analyzed is not read again unless you add `--again`.

It stores the posting with its requirements and shows its ID. Every requirement is an excerpt of the
posting; anything the posting does not say is discarded and listed.

Generate a CV for that posting, from its ID, its link or the file:

```sh
uv run --env-file .env copilot generate data/sample/postings/backend-engineer.md
```

It needs approved variants in the language of the CV (`--lang`, English by default). The first run
downloads the embedding model (1.1 GB).

The CV shows your approved headline and summary for the role that the title of the posting names: `backend`,
`cloud`, `ai`, `full_stack` or, for any other title, `software`. Choose another with `--role`. If
there is no approved one, the CV goes without it. The result shows:

- how well the facts cover each requirement,
- the role, and whether the CV has a headline and a summary,
- the lines that differ from the text you approved, and why,
- the lines that were dropped, and why,
- the facts that have no approved variant in that language,
- the relevant facts and the projects that were left out, because other lines add more.

The CV uses your approved texts. A model shortens a line only to save a page, or when the text does
not pass a check.

The PDF and the Markdown go to `private/cvs`, which Git ignores. They contain your contact details,
so if you choose another folder with `--output`, keep it out of the repository.

Review the draft and approve it:

```sh
uv run --env-file .env copilot approve <cv_id>
```

It shows the whole CV compared with your active base CV in the same language. `=` is equal, `~` is
changed, with the old text below, and `+` is new. What only your base CV has is listed at the end.
Lines that only moved are equal, because a tailored CV reorders them on purpose. If you changed a
fact, a text or your contact details after generating the CV, it asks you to generate it again.

When you send it, record it:

```sh
uv run --env-file .env copilot log-application <cv_id> --channel LinkedIn --notes "Referred by a friend"
```

It only takes an approved CV, and each one is sent once. Use `--date 2026-01-15` for an earlier day
and `--status` if the application has already moved on.

See your applications, and update one when the company answers:

```sh
uv run --env-file .env copilot list-applications --status applied --status interviewing
uv run --env-file .env copilot update-application <application_id> --status interviewing --notes "Call on Monday"
```

The statuses are `applied`, `interviewing`, `offer`, `rejected` and `withdrawn`, and any of them can
follow any other. New notes replace the old ones, which the command shows for the last time. The CV,
the date and the channel never change, because they say what was sent.

## Use it from Claude

`copilot mcp` is an MCP server over standard input and output. From a client such as Claude you can
give a posting by its link or its text, see what your facts cover, generate the CV, try a different wording against the
rules, record the application and propose new courses or certifications. Approving a CV stays in your terminal.

For Claude Desktop, open Settings > Developer > Edit Config and add the server with absolute paths
(`which uv` prints the one of `uv`), then restart the app:

```json
{
  "mcpServers": {
    "cv-copilot": {
      "command": "/absolute/path/to/uv",
      "args": ["run", "--directory", "/absolute/path/to/cv-copilot", "--env-file", ".env", "copilot", "mcp"]
    }
  }
}
```

For Claude Code, run this in the repository folder:

```sh
claude mcp add cv-copilot -- uv run --directory "$PWD" --env-file .env copilot mcp
```

The database has to be running (`make up`), and `.env` needs
`ANTHROPIC_API_KEY` unless you signed in with `ant auth login`. Analyzing, coverage and generating
call the paid API, as their commands do, and are recorded by `copilot spend` under `mcp`.

You can also tell it that you finished a course or got a certification. It proposes the fact, and no
CV can show it until you confirm it:

```sh
uv run --env-file .env copilot verify-fact            # lists what is waiting
uv run --env-file .env copilot verify-fact <fact_id>  # shows it and asks
```

After you confirm, the command prints the entry for your profile file. Paste it there so that the
file stays complete. To throw a proposal away, add `--discard`.

What the tools return enters the conversation: facts, requirements, coverage, CV lines and
applications. They never return your contact details or your evidence.

## Demo environment

The same server runs on AWS over HTTPS, with a key and the fictional profile, and only when it is
turned on. See [infra/README.md](infra/README.md).

## Checks

Run the same checks as CI:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run --env-file .env pytest
```

Without `COPILOT_DATABASE_URL`, `uv run pytest` skips the integration tests. With it, they create
and drop their own temporary databases and never touch the data in the configured one.

Tests replace the embedding model, so they need no download. To check the search with the real one,
which downloads 1.1 GB the first time and works offline afterwards:

```sh
COPILOT_MODEL_TESTS=1 uv run --env-file .env pytest -m model
```

The model is kept in `~/.cache/cv-copilot/models`. Set `FASTEMBED_CACHE_PATH` to use another folder.
On macOS it needs Apple silicon and macOS 14 or later.

Run the evals. They compare the analysis of the fictional postings with the expected one, check that
a project does not pass for work experience, measure the judge against hand-labeled lines, and
generate a CV for every posting to look for claims that no fact supports. They call the real model:

```sh
uv run --env-file .env python -m evals
```

They end with the tokens and the cost of the run. CI does not run them by itself, because each run costs money. Start them for a branch from Actions >
Evals > Run workflow, or with `gh workflow run evals.yml --ref <branch>`, when a change can alter a
decision of the pipeline ([ADR 0012](docs/adr/0012-run-the-evals-by-hand.md)). The workflow needs
the `ANTHROPIC_API_KEY` repository secret.

Every model call is recorded in `private/spend.jsonl`. See what you have spent by day, command and
model:

```sh
uv run copilot spend
```

[Model cost and quality](docs/costs.md) compares Opus, Sonnet and Haiku on each step.

Golden cases measure which facts the selection chooses, without calling a model
([ADR 0018](docs/adr/0018-golden-cases-keep-their-coverage.md)). The public ones:

```sh
uv run python -m evals.golden
```

To make your own, generate a CV for a posting, write its case, correct the `expected` list in
`private/golden/<name>.toml`, and score:

```sh
uv run --env-file .env copilot golden-export posting.md --name posting
uv run --env-file .env copilot golden-score
```

`COPILOT_MODELS` chooses which models review a CV. `quality`, the default, uses Claude Sonnet 5.6 for
coverage and the judge. `economy` uses Claude Haiku 5.5, which is about six times cheaper per run of
the evals. Set it in `.env`, or for one command:

```sh
COPILOT_MODELS=quality uv run --env-file .env copilot generate posting.md
```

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
