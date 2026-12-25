"""The work of each tool, without the protocol (docs/spec.md, section 8).

The server does not trust the model that calls it: it takes IDs and short texts, loads everything
else itself, and runs the same code as the CLI, with the same checks.
"""

from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import contextmanager
from datetime import date, datetime, time
from pathlib import Path
from threading import Lock
from uuid import UUID

from anthropic import Anthropic
from pydantic import BaseModel
from sqlalchemy import Engine, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from copilot.applications import log
from copilot.applications.approval import CVApprovalError, check_cv
from copilot.db import models
from copilot.demo.storage import PublishError
from copilot.domain import (
    ApplicationStatus,
    CoverageStatus,
    Fact,
    FactKind,
    Language,
    RequirementCoverage,
    Role,
    Section,
)
from copilot.facts.credentials import (
    CredentialError,
    Proposal,
    format_date,
    propose_credential,
)
from copilot.llm import LLMError
from copilot.mcp import results
from copilot.mcp.privacy import Redactor
from copilot.pipeline.analysis import AnalysisResult, analyze_posting
from copilot.pipeline.generation import (
    GeneratedCV,
    GenerationError,
    generate_cv,
    report_coverage,
)
from copilot.pipeline.job_boards import JobBoardError
from copilot.pipeline.postings import analyzed_text, analyzed_url, requirements_in_order
from copilot.render import RenderError, Template
from copilot.retrieval import Embedder, search_facts
from copilot.retrieval.index import embed_pending
from copilot.validation import check_variant

WAIT_SECONDS = 40.0
"""Some clients give up on a call after 60 seconds, and generating a CV can take longer."""


class ToolFailure(Exception):
    """The tool cannot do what was asked. The message is safe to show and says what to do."""


_EXPECTED = (
    ToolFailure,
    log.ApplicationError,
    CVApprovalError,
    CredentialError,
    GenerationError,
    JobBoardError,
    LLMError,
    PublishError,
    RenderError,
)


class Copilot:
    def __init__(
        self,
        engine: Engine,
        *,
        client: Callable[[], Anthropic],
        embedder: Embedder,
        output: Path,
        wait_seconds: float = WAIT_SECONDS,
        publish: Callable[[Path], str] | None = None,
    ) -> None:
        self._engine = engine
        self._client = client
        self._embedder = embedder
        self._output = output
        self._wait_seconds = wait_seconds
        # Where the client gets the files, if it is not on this machine: only in the demo.
        self._publish = publish
        # One at a time: two CVs for the same posting would replace each other's coverage.
        self._worker = ThreadPoolExecutor(max_workers=1)
        self._jobs: dict[tuple[UUID, Language, Role | None], Future[results.GeneratedResult]] = {}
        self._jobs_lock = Lock()

    def search_facts(self, query: str, limit: int) -> results.FactSearch:
        with self._session() as session:
            # Embeds what is new first, as `generate` does.
            [embedding] = self._embedder.embed_queries([query])
            embed_pending(session, self._embedder)
            found = search_facts(session, query, embedding, limit=limit)
            session.commit()
            return self._clean(
                session,
                results.FactSearch(facts=[_found_fact(item.fact) for item in found]),
            )

    def add_credential(
        self,
        kind: FactKind,
        *,
        title: str,
        organization: str,
        language: Language,
        completed_on: str | None,
        expires_on: str | None,
        in_progress: bool,
        summary: str | None,
        technologies: list[str],
        evidence: str | None,
    ) -> results.CredentialProposal:
        with self._session() as session:
            proposal = propose_credential(
                session,
                kind=kind,
                title=title,
                organization=organization,
                language=language,
                completed_on=completed_on,
                expires_on=expires_on,
                in_progress=in_progress,
                summary=summary,
                technologies=technologies,
                evidence=evidence,
                check=check_variant,
                today=datetime.now().astimezone().date(),
            )
            session.commit()
            return self._clean(session, _proposal(proposal))

    def analyze_posting(
        self, text: str | None = None, url: str | None = None
    ) -> results.AnalyzedPosting:
        text, url = (text or "").strip(), (url or "").strip()
        if bool(text) == bool(url):
            raise ToolFailure("give the text of the posting or its link, one of the two")

        def analyze(posting: str) -> AnalysisResult:
            return analyze_posting(self._client(), posting)

        with self._session() as session:
            if url:
                stored = analyzed_url(session, url, analyze)
            else:
                stored = analyzed_text(session, text, analyze)
            session.commit()
            row = stored.row
            return self._clean(
                session,
                results.AnalyzedPosting(
                    posting_id=row.id,
                    title=row.title,
                    company=row.company,
                    seniority=row.seniority,
                    location=row.location,
                    requirements=[
                        results.PostingRequirementResult(
                            kind=item.kind, text=item.text, technologies=item.technologies
                        )
                        for item in requirements_in_order(row)
                    ],
                    already_analyzed=stored.already_analyzed,
                    discarded=list(stored.discarded),
                ),
            )

    def coverage_report(self, posting_id: UUID, refresh: bool) -> results.CoverageReport:
        with self._session() as session:
            posting = _posting(session, posting_id)
            coverage = report_coverage(
                session,
                self._client(),
                self._embedder,
                posting,
                today=datetime.now().astimezone().date(),
                refresh=refresh,
            )
            session.commit()
            return self._clean(session, _coverage_report(session, posting, coverage))

    def generate_cv(
        self, posting_id: UUID, language: Language, role: Role | None
    ) -> results.GenerateCV:
        """Start the CV, or pick up the one that is running, and wait a while for it."""
        key = (posting_id, language, role)
        with self._jobs_lock:
            job = self._jobs.get(key)
            if job is None:
                job = self._jobs[key] = self._worker.submit(self._generate, *key)
        done, _ = wait([job], timeout=self._wait_seconds)
        if not done:
            return results.GenerateCV(
                status="running",
                message=(
                    "The CV is still being generated. Call generate_cv again with the same"
                    " arguments to get it: that does not start or pay for another one."
                ),
            )
        with self._jobs_lock:
            # The next call with these arguments asks for a new CV.
            self._jobs.pop(key, None)
        return results.GenerateCV(status="ready", message="The CV is a draft.", cv=job.result())

    def _generate(
        self, posting_id: UUID, language: Language, role: Role | None
    ) -> results.GeneratedResult:
        with self._session() as session:
            cv = generate_cv(
                session,
                self._client(),
                self._embedder,
                _posting(session, posting_id),
                language=language,
                template=Template.BACKEND,
                output=self._output,
                now=datetime.now().astimezone(),
                role=role,
            )
            session.commit()
            result = self._clean(session, _generated(session, cv, language))
            if self._publish is None:
                return result
            # After the redaction, which must not touch the signature of a link.
            return result.model_copy(
                update={
                    "pdf": self._publish(cv.pdf_path),
                    "markdown": self._publish(cv.markdown_path),
                }
            )

    def validate_cv(self, cv_id: UUID, changes: Mapping[int, str]) -> results.Validation:
        with self._session() as session:
            row = session.get(models.CVVersion, cv_id)
            if row is None:
                raise ToolFailure(f"there is no CV {cv_id}")
            problems = check_cv(session, row, changes)
            return self._clean(
                session, results.Validation(cv_id=cv_id, passed=not problems, problems=problems)
            )

    def record_application(
        self,
        cv_id: UUID,
        *,
        channel: str,
        applied_on: date | None,
        status: ApplicationStatus,
        notes: str | None,
    ) -> results.Application:
        now = datetime.now().astimezone()
        applied_at = datetime.combine(applied_on, time()).astimezone() if applied_on else now
        with self._session() as session:
            application = log.log_application(
                session,
                cv_id,
                channel=channel,
                applied_at=applied_at,
                now=now,
                status=status,
                notes=notes,
            )
            session.commit()
            posting = session.get_one(models.Posting, application.posting_id)
            return self._clean(session, _application(application, posting))

    def list_applications(self, statuses: list[ApplicationStatus]) -> results.Applications:
        with self._session() as session:
            rows = log.list_applications(session, statuses)
            return self._clean(
                session,
                results.Applications(applications=[_application(*row) for row in rows]),
            )

    def update_application(
        self, application_id: UUID, *, status: ApplicationStatus | None, notes: str | None
    ) -> results.UpdatedApplication:
        with self._session() as session:
            application, changes = log.update_application(
                session, application_id, status=status, notes=notes
            )
            session.commit()
            posting = session.get_one(models.Posting, application.posting_id)
            return self._clean(
                session,
                results.UpdatedApplication(
                    application=_application(application, posting),
                    changes=list(log.describe_changes(changes)),
                ),
            )

    @contextmanager
    def _session(self) -> Iterator[Session]:
        """A session, with every expected error turned into one that is safe to show."""
        try:
            with Session(self._engine) as session:
                try:
                    yield session
                except _EXPECTED as error:
                    session.rollback()
                    raise ToolFailure(Redactor.load(session).text(str(error))) from error
        except OperationalError as error:
            raise ToolFailure(
                "the database is not reachable. Start it in the repository folder:"
                " docker compose up --detach --wait db"
            ) from error

    def _clean[T: BaseModel](self, session: Session, result: T) -> T:
        return Redactor.load(session).clean(result)


def _posting(session: Session, posting_id: UUID) -> models.Posting:
    row = session.get(models.Posting, posting_id)
    if row is None:
        raise ToolFailure(f"there is no posting {posting_id}. Call analyze_posting first")
    return row


def _proposal(proposal: Proposal) -> results.CredentialProposal:
    fact = Fact.model_validate(proposal.fact)
    [variant] = proposal.fact.variants

    def written(day: date | None) -> str | None:
        return format_date(day, fact.date_precision) if day and fact.date_precision else None

    return results.CredentialProposal(
        fact_id=fact.id,
        kind=fact.kind,
        title=fact.title or "",
        organization=fact.organization or "",
        language=fact.language,
        completed_on=written(fact.end_date),
        expires_on=written(fact.expires_on),
        summary=fact.summary,
        technologies=[technology.name for technology in fact.technologies],
        cv_line=variant.text,
        already_proposed=proposal.already_proposed,
        next_step=(
            "Only the maintainer verifies a fact. In the repository folder, run:"
            f" uv run --env-file .env copilot verify-fact {fact.id}"
        ),
    )


def _found_fact(fact: Fact) -> results.FoundFact:
    return results.FoundFact(
        id=fact.id,
        kind=fact.kind,
        organization=fact.organization,
        title=fact.title,
        start_date=fact.start_date,
        end_date=fact.end_date,
        summary=fact.summary,
        context=fact.context,
        metrics=list(fact.metrics),
        technologies=[technology.name for technology in fact.technologies],
    )


def _coverage_report(
    session: Session, posting: models.Posting, coverage: tuple[RequirementCoverage, ...]
) -> results.CoverageReport:
    ids = {fact_id for item in coverage for fact_id in item.fact_ids}
    summaries: dict[UUID, str] = {
        id_: summary
        for id_, summary in session.execute(
            select(models.Fact.id, models.Fact.summary).where(models.Fact.id.in_(ids))
        )
    }
    by_requirement = {item.requirement_id: item for item in coverage}
    counts = {status: sum(item.status is status for item in coverage) for status in CoverageStatus}
    return results.CoverageReport(
        posting_id=posting.id,
        covered=counts[CoverageStatus.COVERED],
        partial=counts[CoverageStatus.PARTIAL],
        gap=counts[CoverageStatus.GAP],
        requirements=[
            results.CoveredRequirement(
                kind=requirement.kind,
                requirement=requirement.text,
                status=by_requirement[requirement.id].status,
                rationale=by_requirement[requirement.id].rationale,
                facts=[summaries[id_] for id_ in by_requirement[requirement.id].fact_ids],
            )
            for requirement in requirements_in_order(posting)
        ],
    )


def _generated(session: Session, cv: GeneratedCV, language: Language) -> results.GeneratedResult:
    """The report of a CV without its header: the contact details are in the files only."""
    facts = {fact.id: fact for fact in cv.facts}
    posting = session.get_one(models.Posting, cv.row.posting_id)

    def under(fact_ids: tuple[UUID, ...]) -> str | None:
        fact = facts[fact_ids[0]]
        return ", ".join(part for part in (fact.title, fact.organization) if part) or None

    return results.GeneratedResult(
        cv_id=cv.row.id,
        role=cv.role,
        language=language,
        headline_note=_note(cv, Section.HEADLINE, cv.unavailable_headline),
        summary_note=_note(cv, Section.SUMMARY, cv.unavailable_summary),
        uncategorized_skills=list(cv.uncategorized_skills),
        coverage=_coverage_report(session, posting, cv.result.coverage),
        lines=[
            results.Line(
                position=position,
                section=line.plan.section,
                text=line.text,
                under=under(line.plan.fact_ids)
                if line.plan.section in ("experience", "projects")
                else None,
                fact_ids=list(line.plan.fact_ids),
            )
            # The same positions as the stored lines.
            for position, line in enumerate(cv.result.accepted, start=1)
        ],
        rewritten=[
            results.Rewrite(
                approved=line.plan.source,
                used=line.text,
                why="; ".join(f"{item.rule}: {item.reason}" for item in line.why_not_approved)
                or "the approved text would have made the CV a page longer",
            )
            for line in cv.result.accepted
            if line.text != line.plan.source
        ],
        dropped=[
            results.DroppedLine(
                text=line.text,
                why="; ".join(
                    f"{item.rule}: {item.reason}" for item in line.failures[-1].rejections
                ),
            )
            for line in cv.result.dropped
        ],
        without_approved_text=[facts[fact.id].summary for fact in cv.result.without_variant],
        left_out=[fact.summary for fact in cv.result.left_out],
        pdf=str(cv.pdf_path),
        markdown=str(cv.markdown_path),
        next_step=(
            "Only the maintainer approves a CV. In the repository folder, run:"
            f" uv run --env-file .env copilot approve {cv.row.id}"
        ),
    )


def _note(cv: GeneratedCV, section: Section, unavailable: str | None) -> str | None:
    """Why the CV lacks a text that the maintainer writes, or None if it has it."""
    if unavailable is None and not any(line.plan.section is section for line in cv.result.accepted):
        return f"the approved {section} did not pass the checks, see the dropped lines"
    return unavailable


def _application(application: models.Application, posting: models.Posting) -> results.Application:
    return results.Application(
        application_id=application.id,
        cv_id=application.cv_version_id,
        title=posting.title,
        company=posting.company,
        applied_on=application.applied_at.astimezone().date(),
        channel=application.channel,
        status=application.status,
        notes=application.notes,
    )
