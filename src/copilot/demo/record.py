"""Record one real run of the pipeline as an example of the demo (docs/adr/0026):
`python -m copilot.demo.record <profile> <posting file>`.

It costs money. It checks the result again, and saves nothing if a check fails.
"""

import argparse
import subprocess
import tempfile
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from anthropic import Anthropic
from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot import spend
from copilot.db import models
from copilot.db.engine import create_database_engine
from copilot.demo.example import Example, ExamplePosting, RunInfo, build_example
from copilot.demo.profiles import PROFILE_FILES, DemoProfile
from copilot.demo.seed import SeedRefused, require_only
from copilot.domain import Language
from copilot.facts.profile_file import load_profile_file
from copilot.llm import LARGER_MODEL, MODEL, LLMError, Mode, create_client, current_mode
from copilot.pipeline.analysis import analyze_posting
from copilot.pipeline.generation import GenerationError, generate_cv
from copilot.pipeline.postings import analyzed_text
from copilot.pipeline.recheck import broken_rules, rejected_rewrites
from copilot.render import RenderError, Template
from copilot.retrieval import Embedder, LocalEmbedder


class RecordingRefused(RuntimeError):
    """The run was not saved. The message says why."""


POSTINGS = Path("data/sample/postings")
SITE = Path("web")


def record(
    session: Session,
    client: Anthropic,
    embedder: Embedder,
    *,
    profile: DemoProfile,
    posting: Path,
    site: Path,
    commit: str,
    now: datetime,
    clock: Callable[[], float] = time.monotonic,
) -> Path:
    """Return the path of the JSON example; the caller commits."""
    id_ = f"{profile}--{posting.stem}"
    json_path = site / "content/examples" / f"{id_}.json"
    pdf_path = site / "public/examples" / f"{id_}.pdf"

    if not posting.resolve().is_relative_to(POSTINGS.resolve()):
        raise RecordingRefused(f"the posting must be inside {POSTINGS}: {posting}")
    try:
        text = posting.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as error:
        raise RecordingRefused(f"cannot read the posting {posting}") from error
    if not text:
        raise RecordingRefused(f"the posting {posting} is empty")
    if json_path.exists() or pdf_path.exists():
        raise RecordingRefused(f"{json_path} or {pdf_path} already exists")
    if current_mode() is Mode.ECONOMY:
        raise RecordingRefused("examples are recorded in quality mode: unset COPILOT_MODELS")
    try:
        require_only(session, load_profile_file(PROFILE_FILES[profile]))
    except SeedRefused as error:
        raise RecordingRefused(
            f"this is not the database of {profile}: use the one that was seeded with it"
        ) from error
    if session.scalars(select(models.Profile)).first() is None:
        raise RecordingRefused(
            f"the database is empty: run python -m copilot.demo.seed {profile} first"
        )

    started = clock()
    # A stored analysis would make the recorded time shorter than the one of a real run.
    row = analyzed_text(session, text, lambda body: analyze_posting(client, body), again=True).row
    with tempfile.TemporaryDirectory() as folder:
        cv = generate_cv(
            session,
            client,
            embedder,
            row,
            language=Language.EN,
            template=Template.BACKEND,
            output=Path(folder),
            now=now,
        )
        finished = clock()
        pdf = cv.pdf_path.read_bytes()

    problems = [
        *broken_rules(cv.given, cv.result),
        *rejected_rewrites(client, cv.given, cv.result),
    ]
    if problems:
        raise RecordingRefused("\n".join(problems))

    example = build_example(
        cv.result,
        id=id_,
        profile=profile,
        posting=ExamplePosting(title=row.title, company=row.company, text=row.raw_text),
        requirements=cv.requirements,
        facts=cv.facts,
        role=cv.role,
        language=Language.EN,
        run=RunInfo(
            recorded_at=now,
            commit=commit,
            models=(MODEL, LARGER_MODEL),
            seconds=round(finished - started),
        ),
    )

    json_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.write_bytes(pdf)
    json_path.write_text(example.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return json_path


def _git(*command: str) -> str:
    return subprocess.run(["git", *command], capture_output=True, check=True, text=True).stdout


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=[profile.value for profile in DemoProfile])
    parser.add_argument("posting", type=Path)
    options = parser.parse_args(arguments)

    # The example names its commit, so what it ran with must be in that commit.
    changed = _git("status", "--porcelain", "--untracked-files=all", "--", "src", "data")
    if changed:
        raise SystemExit(f"Error: commit these changes before recording:\n{changed.rstrip()}")

    engine = create_database_engine()
    stop_recording = spend.record("demo-record")
    try:
        with Session(engine) as session:
            path = record(
                session,
                create_client(),
                LocalEmbedder(),
                profile=DemoProfile(options.profile),
                posting=options.posting,
                site=SITE,
                commit=_git("rev-parse", "HEAD").strip(),
                now=datetime.now(UTC),
            )
            session.commit()
    except (RecordingRefused, LLMError, GenerationError, RenderError) as error:
        raise SystemExit(f"Error: {error}") from error
    finally:
        stop_recording()
        engine.dispose()

    example = Example.model_validate_json(path.read_text(encoding="utf-8"))
    rejected = sum(len(line.rejected) for line in (*example.lines, *example.dropped))
    print(f"Example: {example.id}")
    print(f"Seconds: {example.run.seconds}")
    print(f"Rejected texts: {rejected}")
    print(f"Dropped lines: {len(example.dropped)}")
    print(f"Files: {path} and {SITE / 'public/examples' / f'{example.id}.pdf'}")


if __name__ == "__main__":
    main()
