# T-07: Measure the first two recordings

Branch: `feat/m3-first-recordings`
Needs: T-04 and T-06 merged
Covers: M3, "the rejected lines" and "zero unsupported claims". The measurement that ADR 0026 waits for

## Goal

Two real examples in the repository, a free check that keeps them true, and the numbers that decide how
the rest is recorded.

## Read first

- `docs/adr/0026-the-open-demo-replays-recorded-runs.md`
- `src/copilot/demo/record.py` and `src/copilot/demo/example.py`
- `evals/sample.py`: `load_sample_profile`

## Change

The owner records first, as "For the owner" says, and commits the four files. Then:

1. Create `tests/demo/test_recorded_examples.py`. For each JSON in `web/content/examples/`, it loads the profile file and runs `validate_cv_line` on every accepted line. All it needs comes from `load_sample_profile(<profile file>)` and the JSON: the facts, the `variants`, `language`, the technologies of the profile and of the requirements as `known_technologies`, and, for the headline and the summary, `role_text(section, role, language)`.
2. Write the measured cost and seconds of each run in `docs/costs.md`.

## New dependencies

None.

## Done when

- [x] Two JSON files and two PDFs, exactly as the command wrote them
- [x] The new test finds 0 rejections in both, and at least 2 files, so that an empty folder fails
- [x] The JSON of `senior-backend` has the 7 requirements of `evals/` for that posting, or the report says which one differs. It is a real run: a difference is reported, not corrected
- [x] The same check finds the rule `numbers` in a line of `senior-backend` with the approved text of `acme-event-pipeline` where "400,000" is changed to "500,000". It does not depend on what was recorded
- [x] The JSON of `ai-engineer` or the one of `senior-backend` has a rejected text. If neither has one, do not record again: report it, and the owner decides (ADR 0026, "When to revisit")
- [x] The full check passes

## Not in this task

The other examples (T-13), and any change of a prompt or a profile to get another result.

## For the owner

Before the executor starts. The limit that you approved on 2026-12-31 is US$2 for all the evals and
recordings of M3.

1. Run the evals once (about US$0.46), because the selection changed after the last run in `docs/costs.md`. If they fail, stop: nothing is recorded until that is fixed.
2. Record, with a new database for each profile and never the one with your real data. For `senior-backend` with `backend-engineer.md`, and then for `ai-engineer` with `ai-engineer.md`:

   ```sh
   docker compose exec db createdb -U copilot demo_senior_backend
   export COPILOT_DATABASE_URL=postgresql://copilot:copilot@127.0.0.1:5432/demo_senior_backend
   uv run alembic upgrade head
   uv run python -m copilot.demo.seed senior-backend
   uv run python -m copilot.demo.record senior-backend data/sample/postings/backend-engineer.md
   ```

   The key of the API is in your environment. A worker never reads `.env`.

At the end:

Read both PDFs against the profile. Look for a claim that the profile does not make.

## Report (executor)

| Example | Cost | Seconds | Pages | Rejected texts | Dropped lines |
| --- | --- | --- | --- | --- | --- |
| `senior-backend--backend-engineer` | US$0.057 | 25 | 1 | 1 | 0 |
| `ai-engineer--ai-engineer` | US$0.090 | 48 | 2 | 2 | 0 |

- The evals ran once before and passed, for US$0.475. All together: US$0.62 of the US$2 of M3.
- The owner asked the coordinator to run the commands. Each one ran once, with a new database for each profile, and the four files are as the command wrote them.
- The requirements of both postings are the ones of `evals/`. Only the final period of each text is different.
- The best rejection to show is in `ai-engineer`: the draft added "for everyday support work", which no fact says, and the rule `meaning` rejected it.
- No line was dropped in either run, so there is no example of that yet.
- The coordinator compared both PDFs with their profiles and found no claim that they do not make.
- Full check with the database: 809 tests passed and 23 were skipped, which need the real embedding model. Lint, formatting, types and the four commands of the site pass.
- The local model wrote the test, and another session of it reviewed the test and the table of costs, with no real defects.
