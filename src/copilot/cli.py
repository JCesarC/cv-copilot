"""Command-line interface (docs/spec.md, section 8)."""

import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, NoReturn
from uuid import UUID

import typer
from sqlalchemy.orm import Session

from copilot import spend as ledger
from copilot.applications import log
from copilot.applications.approval import (
    CVApprovalError,
    CVReview,
    approve_cv,
    describe_review,
)
from copilot.db import models
from copilot.db.engine import create_database_engine
from copilot.domain import (
    ApplicationStatus,
    Fact,
    FactVariant,
    Language,
    Role,
    RoleText,
    Section,
)
from copilot.facts import approval, credentials
from copilot.facts.ingest import (
    apply_import,
    pending_role_texts,
    pending_variants,
    plan_import,
)
from copilot.facts.profile_file import ProfileFileError, load_profile_file, read_base_cv
from copilot.facts.review import (
    describe_import,
    describe_pending_role_texts,
    describe_pending_variants,
    describe_proposal,
    describe_role_text,
    describe_variant,
)
from copilot.llm import LLMError, create_client, current_mode
from copilot.pipeline.analysis import AnalysisResult, analyze_posting
from copilot.pipeline.generation import (
    GenerationError,
    describe_cv,
    generate_cv,
    load_facts,
    load_role_text,
)
from copilot.pipeline.golden import GoldenError, export_case, load_case, score_case
from copilot.pipeline.job_boards import JobBoardError, is_url
from copilot.pipeline.postings import (
    StoredPosting,
    analyzed_text,
    analyzed_url,
    describe_posting,
    find_posting,
)
from copilot.pipeline.roles import role_from_title
from copilot.render import RenderError, Template
from copilot.retrieval import LocalEmbedder
from copilot.validation import check_role_text, check_variant

CVS_FOLDER = Path("private/cvs")
GOLDEN_FOLDER = Path("private/golden")

app = typer.Typer(
    help="Tailor a CV to a job posting using only verified facts.",
    no_args_is_help=True,
)


def _fail(message: object) -> NoReturn:
    typer.echo(f"Error: {message}", err=True)
    raise typer.Exit(code=1)


@contextmanager
def _database_session() -> Iterator[Session]:
    try:
        engine = create_database_engine()
    except RuntimeError as error:
        _fail(error)
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


def _print_version(requested: bool) -> None:
    if requested:
        typer.echo(version("cv-copilot"))
        raise typer.Exit


@app.callback()
def main(
    ctx: typer.Context,
    _version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_print_version, is_eager=True, help="Show the version and exit."
        ),
    ] = False,
) -> None:
    """Tailor a CV to a job posting using only verified facts."""
    ctx.call_on_close(ledger.record(ctx.invoked_subcommand or ""))


@app.command()
def spend() -> None:
    """Show what the model calls have cost, by day, command and model."""
    try:
        calls = ledger.read_ledger(ledger.LEDGER)
    except (OSError, ValueError) as error:
        _fail(error)
    for line in ledger.describe_spend(calls):
        typer.echo(line)


@app.command()
def ingest_facts(
    path: Annotated[
        Path, typer.Argument(help="Profile file (TOML). See data/sample/profile.toml.")
    ],
) -> None:
    """Import facts, contact details and base CVs from a profile file, after you confirm them."""
    try:
        file = load_profile_file(path)
        base_cvs = [read_base_cv(entry, path) for entry in file.base_cvs]
        with _database_session() as session:
            plan = plan_import(session, file, base_cvs)
            for line in describe_import(plan):
                typer.echo(line)
            if not plan.is_empty:
                typer.echo()
                if not typer.confirm("Is all of this true? Facts are saved as verified"):
                    typer.echo("Nothing was saved.")
                    raise typer.Exit(code=1)
                apply_import(session, plan, now=datetime.now(UTC))
                session.commit()
                typer.echo("Saved.")
            for line in describe_pending_variants(pending_variants(session, plan), file):
                typer.echo(line)
            for line in describe_pending_role_texts(pending_role_texts(session, plan)):
                typer.echo(line)
    except ProfileFileError as error:
        _fail(error)


@app.command()
def approve_variant(
    variant_id: Annotated[UUID, typer.Argument(help="Variant to approve.")],
) -> None:
    """Approve a variant, so that CVs in its language can use it."""

    def confirm(variant: FactVariant, fact: Fact) -> bool:
        for line in describe_variant(variant, fact):
            typer.echo(line)
        typer.echo()
        return typer.confirm("Does the variant say the same as the fact?")

    try:
        with _database_session() as session:
            approved = approval.approve_variant(
                session, variant_id, check=check_variant, confirm=confirm, now=datetime.now(UTC)
            )
            if not approved:
                typer.echo("The variant was not approved.")
                raise typer.Exit(code=1)
            session.commit()
            typer.echo("Approved.")
    except approval.TextRejectedError as error:
        _fail(f"the variant claims something that its fact does not show.\n{error}")
    except approval.ApprovalError as error:
        _fail(error)


@app.command()
def verify_fact(
    fact_id: Annotated[
        UUID | None, typer.Argument(help="Proposed fact. Without it, the proposals are listed.")
    ] = None,
    discard: Annotated[
        bool, typer.Option("--discard", help="Delete the proposal instead of verifying it.")
    ] = False,
) -> None:
    """Verify a course or certification that was proposed, so that CVs can show it."""

    def confirm(fact: Fact, variants: Sequence[FactVariant]) -> bool:
        for line in describe_proposal(fact, variants):
            typer.echo(line)
        typer.echo()
        if discard:
            return typer.confirm("Delete this proposal?")
        return typer.confirm("Is all of this true, and can a CV show that line?")

    try:
        with _database_session() as session:
            if fact_id is None:
                _list_proposals(session)
            elif discard:
                if not credentials.discard_fact(session, fact_id, confirm=confirm):
                    typer.echo("The proposal was kept.")
                    raise typer.Exit(code=1)
                session.commit()
                typer.echo("Deleted.")
            else:
                row = credentials.verify_fact(
                    session, fact_id, check=check_variant, confirm=confirm, now=datetime.now(UTC)
                )
                if row is None:
                    typer.echo("The fact was not verified. No CV can use it.")
                    raise typer.Exit(code=1)
                entry = credentials.profile_entry(row)
                session.commit()
                typer.echo("Verified.")
                if entry:
                    typer.echo("\nTo keep it in your profile file too, add:\n")
                    for line in entry:
                        typer.echo(line)
    except approval.TextRejectedError as error:
        _fail(f"the line claims something that the fact does not show.\n{error}")
    except approval.ApprovalError as error:
        _fail(error)


def _list_proposals(session: Session) -> None:
    rows = credentials.pending_facts(session)
    if not rows:
        typer.echo("No fact is waiting to be verified.")
        return
    typer.echo("Waiting to be verified (copilot verify-fact <id>):")
    for row in rows:
        header = ", ".join(part for part in (row.title, row.organization) if part)
        typer.echo(f"  {row.id}  {row.kind}: {header}")


@app.command()
def approve_headline(
    headline_id: Annotated[UUID, typer.Argument(help="Headline to approve.")],
) -> None:
    """Approve the headline of a role, so that CVs in its language can show it under your name."""
    _approve_role_text(headline_id, Section.HEADLINE)


@app.command()
def approve_summary(
    summary_id: Annotated[UUID, typer.Argument(help="Summary to approve.")],
) -> None:
    """Approve the summary of a role, so that CVs in its language can open with it."""
    _approve_role_text(summary_id, Section.SUMMARY)


def _approve_role_text(text_id: UUID, section: Section) -> None:
    def confirm(role_text: RoleText, facts: Sequence[Fact]) -> bool:
        for line in describe_role_text(role_text, facts):
            typer.echo(line)
        typer.echo()
        return typer.confirm(f"Do these facts support everything that the {section} says?")

    try:
        with _database_session() as session:
            approved = approval.approve_role_text(
                session,
                text_id,
                section=section,
                check=check_role_text,
                confirm=confirm,
                now=datetime.now(UTC),
            )
            if not approved:
                typer.echo(f"The {section} was not approved.")
                raise typer.Exit(code=1)
            session.commit()
            typer.echo("Approved.")
    except approval.TextRejectedError as error:
        _fail(f"the {section} claims something that its facts do not show.\n{error}")
    except approval.ApprovalError as error:
        _fail(error)


def _show_discarded(values: Sequence[str]) -> None:
    if values:
        typer.echo("\nDISCARDED, because the posting does not say it")
        for value in values:
            typer.echo(f"  - {value}")


def _analyze_text(text: str) -> AnalysisResult:
    return analyze_posting(create_client(), text)


def _posting_text(source: str, unreadable: str = "is not a readable file") -> str:
    """The text of a posting file, or of standard input for `-`."""
    try:
        if source == "-":
            text = typer.get_text_stream("stdin", encoding="utf-8").read()
        else:
            text = Path(source).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        _fail(f"{source} {unreadable}: {error}")
    return text.strip() or _fail("the posting is empty")


@app.command()
def analyze(
    posting: Annotated[
        str,
        typer.Argument(
            help="Link to a Greenhouse, Lever or Ashby posting, file with its text, or - for stdin."
        ),
    ],
    again: Annotated[
        bool, typer.Option("--again", help="Analyze a posting that is already stored once more.")
    ] = False,
) -> None:
    """Extract the requirements of a job posting and store them."""
    text = None if is_url(posting) else _posting_text(posting)
    try:
        with _database_session() as session:
            stored: StoredPosting
            if text is None:
                stored = analyzed_url(session, posting, _analyze_text, again=again)
            else:
                stored = analyzed_text(session, text, _analyze_text, again=again)
            session.commit()
            if stored.already_analyzed:
                typer.echo("Already analyzed. Use --again to repeat it.")
            for line in describe_posting(stored.row):
                typer.echo(line)
            _show_discarded(stored.discarded)
    except (LLMError, JobBoardError) as error:
        _fail(error)


def _analyzed_posting(session: Session, posting: str) -> models.Posting:
    """The posting with this ID, link or file. A link or a file is analyzed if it is new."""
    try:
        row = session.get(models.Posting, UUID(posting))
    except ValueError:
        pass
    else:
        return row or _fail(f"there is no posting {posting}")

    def analyze_new(text: str) -> AnalysisResult:
        typer.echo("Analyzing the posting...", err=True)
        return _analyze_text(text)

    if is_url(posting):
        stored = analyzed_url(session, posting, analyze_new)
    else:
        text = _posting_text(posting, "is neither the ID of a posting nor a readable file")
        stored = analyzed_text(session, text, analyze_new)
    session.commit()  # The analysis is paid for, whatever happens next.
    _show_discarded(stored.discarded)
    return stored.row


@app.command()
def generate(
    posting: Annotated[
        str,
        typer.Argument(help="ID of an analyzed posting, its link, or a file with its text."),
    ],
    template: Annotated[Template, typer.Option(help="Design of the CV.")] = Template.BACKEND,
    lang: Annotated[Language, typer.Option(help="Language of the CV.")] = Language.EN,
    role: Annotated[
        Role | None,
        typer.Option(help="Role that the CV is for. By default, the one that the title names."),
    ] = None,
    output: Annotated[
        Path, typer.Option(help="Folder for the PDF and the Markdown. Keep it out of Git.")
    ] = CVS_FOLDER,
) -> None:
    """Generate a validated CV draft for a job posting."""
    try:
        typer.echo(f"Models: {current_mode()}", err=True)  # Before anything is paid for.
        with _database_session() as session:
            row = _analyzed_posting(session, posting)
            typer.echo("Generating the CV. It can take a few minutes...", err=True)
            cv = generate_cv(
                session,
                create_client(),
                LocalEmbedder(),
                row,
                language=lang,
                template=template,
                output=output,
                now=datetime.now().astimezone(),
                role=role,
            )
            session.commit()
            for line in describe_cv(cv):
                typer.echo(line)
    except (LLMError, JobBoardError, GenerationError, RenderError) as error:
        _fail(error)


@app.command()
def approve(
    cv_id: Annotated[UUID, typer.Argument(help="CV version to approve.")],
    output: Annotated[
        Path, typer.Option(help="Folder of the PDF, if you gave another one to generate.")
    ] = CVS_FOLDER,
) -> None:
    """Approve a CV version after reviewing its diff against the base CV."""

    def confirm(review: CVReview) -> bool:
        for line in describe_review(review):
            typer.echo(line)
        typer.echo()
        return typer.confirm("Is everything in this CV true, and do you want to send it?")

    try:
        with _database_session() as session:
            if not approve_cv(
                session, cv_id, output=output, confirm=confirm, now=datetime.now(UTC)
            ):
                typer.echo("The CV was not approved. It is still a draft.")
                raise typer.Exit(code=1)
            session.commit()
            typer.echo("Approved. When you send it:")
            typer.echo(f"  copilot log-application {cv_id} --channel <where>")
    except (CVApprovalError, RenderError) as error:
        _fail(error)


@app.command()
def golden_export(
    posting: Annotated[str, typer.Argument(help="ID or file of a posting that has a CV.")],
    name: Annotated[str, typer.Option(help="Name of the case file, without extension.")],
    profile: Annotated[
        Path, typer.Option(help="Your profile file, to name the facts by their keys.")
    ] = Path("private/profile.toml"),
    folder: Annotated[Path, typer.Option(help="Keep it out of Git.")] = GOLDEN_FOLDER,
) -> None:
    """Write a golden case to correct by hand: the facts that the CV should have."""
    path = folder / f"{name}.toml"
    if path.exists():
        _fail(f"{path} exists, and it may have your choices. Delete it or take another name")
    try:
        keys = {entry.id: entry.key for entry in load_profile_file(profile).facts}
        with _database_session() as session:
            try:
                row = session.get(models.Posting, UUID(posting))
            except ValueError:
                row = find_posting(session, Path(posting).read_text(encoding="utf-8").strip())
            if row is None:
                _fail(f"there is no analyzed posting for {posting}. Run generate on it first")
            text = export_case(session, row, keys)
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except (OSError, UnicodeDecodeError, ProfileFileError, GenerationError) as error:
        _fail(error)
    typer.echo(f"Written: {path}")


@app.command()
def golden_score(
    folder: Annotated[Path, typer.Option(help="Folder of the case files.")] = GOLDEN_FOLDER,
) -> None:
    """Compare what the selection chooses with your golden cases. It calls no model."""
    paths = sorted(folder.glob("*.toml"))
    if not paths:
        _fail(f"there are no cases in {folder}")
    scores = []
    try:
        with _database_session() as session:
            for path in paths:
                case = load_case(path)
                facts, variants = load_facts(session, case.language)
                role = case.role or role_from_title(case.title)
                summary, _ = load_role_text(session, Section.SUMMARY, role, case.language)
                score = score_case(case, facts=facts, variants=variants, summary=summary)
                names = {fact.id: fact.summary for fact in facts}
                typer.echo(
                    f"{path.stem}: precision {score.precision:.2f}, recall {score.recall:.2f}"
                )
                for label, ids in (("missed", score.missed), ("extra", score.extra)):
                    for id_ in ids:
                        typer.echo(f"    {label}: {names[id_]}")
                scores.append(score)
    except (GoldenError, GenerationError) as error:
        _fail(error)
    precision = sum(score.precision for score in scores) / len(scores)
    recall = sum(score.recall for score in scores) / len(scores)
    typer.echo(f"TOTAL ({len(scores)} cases): precision {precision:.2f}, recall {recall:.2f}")


@app.command()
def log_application(
    cv_id: Annotated[UUID, typer.Argument(help="Approved CV version that was sent.")],
    channel: Annotated[
        str, typer.Option(help="Where it was sent, for example LinkedIn, email or a referral.")
    ],
    date: Annotated[
        datetime | None,
        typer.Option(formats=["%Y-%m-%d"], help="Day when it was sent. By default, today."),
    ] = None,
    status: Annotated[
        ApplicationStatus, typer.Option(help="Current status of the application.")
    ] = ApplicationStatus.APPLIED,
    notes: Annotated[str | None, typer.Option(help="Anything to remember.")] = None,
) -> None:
    """Record an application that was sent with an approved CV."""
    now = datetime.now().astimezone()
    try:
        with _database_session() as session:
            application = log.log_application(
                session,
                cv_id,
                channel=channel,
                applied_at=date.astimezone() if date else now,
                now=now,
                status=status,
                notes=notes,
            )
            session.commit()
            posting = session.get_one(models.Posting, application.posting_id)
            for line in log.describe_application(application, posting):
                typer.echo(line)
            typer.echo("When it moves on:")
            typer.echo(f"  copilot update-application {application.id} --status <status>")
    except log.ApplicationError as error:
        _fail(error)


@app.command()
def list_applications(
    status: Annotated[
        list[ApplicationStatus] | None,
        typer.Option(help="Show only this status. Repeat it to show several."),
    ] = None,
) -> None:
    """List the applications with their status and ID, from the newest to the oldest."""
    with _database_session() as session:
        for line in log.describe_applications(log.list_applications(session, status or ())):
            typer.echo(line)


@app.command()
def update_application(
    application_id: Annotated[
        UUID, typer.Argument(help="Application to update. See copilot list-applications.")
    ],
    status: Annotated[
        ApplicationStatus | None, typer.Option(help="New status of the application.")
    ] = None,
    notes: Annotated[
        str | None,
        typer.Option(help='Notes that replace the stored ones. Use "" to remove them.'),
    ] = None,
) -> None:
    """Change the status or the notes of an application."""
    try:
        with _database_session() as session:
            application, changes = log.update_application(
                session, application_id, status=status, notes=notes
            )
            session.commit()
            posting = session.get_one(models.Posting, application.posting_id)
            for line in log.describe_application(application, posting):
                typer.echo(line)
            typer.echo()
            for line in log.describe_changes(changes):
                typer.echo(line)
    except log.ApplicationError as error:
        _fail(error)


@app.command()
def mcp(
    http: Annotated[
        bool,
        typer.Option(
            "--http",
            help="Serve over HTTP with the key in COPILOT_MCP_KEY, as the demo does.",
        ),
    ] = False,
    host: Annotated[str, typer.Option(help="Address to listen on, with --http.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="Port to listen on, with --http.")] = 8000,
) -> None:
    """Serve the tools to an MCP client, such as Claude Desktop, over standard input and output."""
    # The SDK takes a moment to import, and no other command needs it.
    from copilot.mcp.server import build_server
    from copilot.mcp.tools import WAIT_SECONDS, Copilot

    try:
        engine = create_database_engine()
    except RuntimeError as error:
        _fail(error)
    publish = None
    wait_seconds = WAIT_SECONDS
    if http:
        import uvicorn

        from copilot.demo.storage import BUCKET_VARIABLE, S3Files
        from copilot.mcp.http import KEY_VARIABLE, build_app
        from copilot.mcp.http import WAIT_SECONDS as HTTP_WAIT_SECONDS

        wait_seconds = HTTP_WAIT_SECONDS
        if bucket := os.environ.get(BUCKET_VARIABLE):
            publish = S3Files(bucket).publish
    copilot = Copilot(
        engine,
        client=create_client,
        embedder=LocalEmbedder(),
        output=CVS_FOLDER,
        wait_seconds=wait_seconds,
        publish=publish,
    )
    server = build_server(copilot)
    if not http:
        server.run("stdio")
        return
    try:
        app = build_app(server, os.environ.get(KEY_VARIABLE, ""))
    except ValueError as error:
        _fail(error)
    uvicorn.run(app, host=host, port=port, ws="none", access_log=False)


if __name__ == "__main__":
    app()
