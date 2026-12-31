# Working agreement

- Product, architecture and milestones: `docs/spec.md`. Section 14 has the acceptance criteria.
- Decisions: `docs/adr/`. A new architecture decision gets the next number.
- Cost of the models: `docs/costs.md`. AWS environment: `infra/README.md`.
- Task cards: `docs/tasks/T-XX.md`. A card whose report is filled in on the main branch is done.

If a task card and those documents disagree, stop and report it.

## Roles

| Role | Does | Does not |
| --- | --- | --- |
| Coordinator | Decides architecture with the owner, writes task cards, delegates them, reviews diffs | Merge, change scope alone, or write the code of a card, except when it is stuck |
| Executor | Implements one card at a time, commits, pushes, opens the pull request and reports | Decide architecture, add dependencies, touch files outside the card |
| Owner | Decides scope, tests by hand, approves and merges | |

You are the executor if your session started with a task card or a part of one. You are the coordinator only if the owner says so. The coordinator uses the `coordinate` skill.

## Rules for the executor

- Do only what the card asks. Note other problems in the report; do not fix them.
- Look at a similar existing file before writing a new one, and follow its pattern.
- Check the installed version of a library before using an API you are not sure about.
- No disabled lint rules or skipped tests. Never change an expected value to make a test pass.
- Test data is invented.
- If something is missing or unclear, stop and ask in the report. After two failed attempts on the same problem, stop and report.
- `src/copilot/domain.py` holds the types shared by every module. It never accesses the database or a model.
- Calls to the Anthropic API go through `src/copilot/llm.py`.
- Every line of a CV must be backed by verified facts. Never loosen a rule in `src/copilot/validation/` to make a line pass.
- No MCP tool approves a CV or verifies a fact. Only the owner does, in the terminal.
- The name and contact details of a profile never reach a prompt.
- Never read, copy or commit `private/` or `.env`: they hold real personal data and keys. Use `data/sample/`.
- A change in `src/copilot/db/models.py` needs an Alembic migration, reviewed by hand.
- Code, comments, documents, commits and pull requests are in English. Types pass `mypy` in strict mode.

## Git

- One branch and one worktree per task, from the main branch.
- Branches: `<type>/<milestone>-<short-description>`.
- Small commits, Conventional Commits. The title of the pull request too.
- Add files by name. Tick a checklist item only if it is true.
- Commits use the owner's git identity. No co-author trailers or "Generated with" lines.
- Only the owner merges. No force-push, no push to the main branch.

## Ask the owner first

New dependency, architecture or data model change, deleting files outside the card, secrets, CI settings, or anything that costs money, such as the evals that call the model, `copilot analyze`, `copilot generate` and anything on AWS.

## Commands

| Command | Does |
| --- | --- |
| `uv run pytest` | Unit tests. Skips the integration tests without `COPILOT_DATABASE_URL`. Workers run it without approval |
| `uv run ruff check .` | Lint. Workers run it without approval |
| `uv run ruff format --check .` | Formatting. Workers run it without approval |
| `uv run ruff format .` | Corrects the formatting. Workers run it without approval |
| `uv run mypy` | Types. Workers run it without approval |
| `npm --prefix web run lint` | Lint of the site. Workers run it without approval |
| `npm --prefix web run types` | Types of the site. Workers run it without approval |
| `npm --prefix web test` | Tests of the site. Workers run it without approval |
| `npm --prefix web run build` | Builds the site in `web/dist/`. Workers run it without approval |
| `docker compose up --detach --wait db` | Starts the database for the integration tests |

Full check, before every pull request: lint, formatting, types, the four commands of the site, and
`uv run pytest` with `COPILOT_DATABASE_URL=postgresql://copilot:copilot@127.0.0.1:5432/copilot`, as in
CI. The integration tests create and drop their own temporary databases. The coordinator runs the part
that needs the database, because workers cannot.

Worker permission check: passed on 2026-12-31
