# T-06: Record a run as an example

Branch: `feat/m3-record-command`
Needs: T-01, T-02 and T-05 merged
Covers: section 8, "the output of a real run of the pipeline, made once, saved as it came out". M3, "zero unsupported claims". ADR 0026

## Goal

One command that runs the pipeline for a demo profile and a sample posting, checks the result again,
and saves the JSON and the PDF.

## Read first

- `docs/adr/0026-the-open-demo-replays-recorded-runs.md`
- `src/copilot/demo/example.py` and `src/copilot/demo/seed.py`
- `src/copilot/cli.py`: `_analyzed_posting` and `generate`
- `src/copilot/pipeline/recheck.py`
- `tests/integration/test_demo.py`, `test_a_demo_cv_is_returned_as_links`: how a test replaces the analysis and runs `generate_cv`

## Change

Create `src/copilot/demo/record.py`:

```python
class RecordingRefused(RuntimeError): ...

def record(
    session: Session, client: Anthropic, embedder: Embedder, *,
    profile: DemoProfile, posting: Path, site: Path, commit: str, now: datetime,
    clock: Callable[[], float] = time.monotonic,
) -> Path
```

- `python -m copilot.demo.record <profile> <posting file>`. `site` is `web`.
- Before any model call it refuses: a database that is not the one of that profile (`require_only`), an example that exists, a posting outside `data/sample/postings/`, `COPILOT_MODELS=economy`, and, in `main`, a repository with uncommitted changes in `src/` or `data/`, because the example names its commit.
- It analyzes the text, calls `generate_cv` in English with the role of the title, and builds the example.
- `run.models` is `(MODEL, LARGER_MODEL)` of `copilot.llm`.
- `run.seconds` is the time from before the analysis until `generate_cv` returns, rounded. It reads `clock` twice.
- It runs `broken_rules` and `rejected_rewrites` on `cv.given` and `cv.result`. If they find something, it raises `RecordingRefused` with what they found and saves nothing. `main` prints it and ends with exit code 1.
- It writes `<site>/content/examples/<id>.json`, indented by 2 with a final line break, and `<site>/public/examples/<id>.pdf`. The files of `generate_cv` go to a temporary folder.
- Model calls go to the spend ledger with the command `demo-record`.
- It prints the ID, the seconds, the number of rejected texts (every entry of `rejected`) and of dropped lines, and both paths.

Create `tests/integration/test_demo_record.py`.

## New dependencies

None.

## Done when

With the fake model, `backend-engineer.md`, the profile `senior-backend` and a temporary `site`:

- [x] It writes `senior-backend--backend-engineer.json` and `.pdf`. The JSON loads as an `Example` with 7 requirements, and the PDF starts with `%PDF`
- [x] With a `clock` that gives 10.0 and then 57.6, `run.seconds` is 48
- [x] The second run with the same arguments raises `RecordingRefused` and makes 0 model calls
- [x] In the database of another person ("Other Person", `other@example.com`) → `RecordingRefused`, 0 model calls and no file
- [x] With `COPILOT_MODELS=economy` → `RecordingRefused`, 0 model calls
- [x] `main` in a temporary Git repository with a changed file in `data/` → exit code 1, a message that names the file, and no connection to the database
- [x] The posting `/tmp/x.md` → `RecordingRefused`, 0 model calls
- [x] A judge that rejects `APPROVED` of `test_graph.py`, a draft "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day.", and a judge that accepts that draft the first time and rejects it the second with "Changed." → `RecordingRefused` whose message contains "meaning: Changed.", and no file
- [x] The full check passes

## Not in this task

Recording real examples: it costs money, and it is T-07. Do not run the command with a real model.

## For the owner

Nothing.

## Report (executor)

- `record()` makes one real run, checks the result again and saves the JSON and the PDF. `main` adds the check of uncommitted changes, the spend ledger and the printed summary.
- Three details that the card did not say: the posting is always analyzed again, so that the recorded seconds are the ones of a real run; a database without a profile is refused before any model call; and the template is always `backend`.
- Full check with the database: lint, formatting, types and the four commands of the site pass; 802 tests passed and 23 were skipped, which need the real embedding model.
- Not done: a real recording, because it costs money. The tests use prepared answers. The first real run is in T-07.
- The local model wrote the code and most of the tests, in short tasks. The coordinator wrote the helpers and the first two tests.
- Reviewed by the coordinator and by a second session of the local model, with no defects. That session read the card and `record.py`, not the tests.
