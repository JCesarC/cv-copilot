"""The MCP server: names, inputs and descriptions of the tools. The work is in `tools`."""

from collections.abc import Callable
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from copilot.domain import ApplicationStatus, FactKind, Language, Role
from copilot.mcp import results
from copilot.mcp.tools import Copilot, ToolFailure
from copilot.pipeline.job_boards import MAX_TEXT

INSTRUCTIONS = """\
CV Copilot tailors the maintainer's CV to a job posting using only verified facts.

To apply to a posting: analyze_posting with its link or its full text, coverage_report to show \
what the facts support and what is missing, generate_cv, and show the maintainer the lines, what \
was rewritten, dropped or left out, and the next step. Only the maintainer approves a CV, in a \
terminal. After they sent it, record_application.

When the maintainer says that they finished a course or got a certification, add_credential \
proposes it. It is not part of any CV until they verify it in a terminal.

Never present a line, a number or a skill that a tool did not return as part of the CV. Report the \
gaps as gaps.\
"""

_READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
_WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
_PAID = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True)

ShortText = Annotated[str, Field(min_length=1, max_length=200)]
PartialDateText = Annotated[str, Field(pattern=r"^\d{4}(-\d{2}(-\d{2})?)?$")]
Channel = Annotated[str, Field(min_length=1, max_length=200)]
Notes = Annotated[str, Field(max_length=2000)]
LineText = Annotated[str, Field(min_length=1, max_length=1000)]


def _call[T](work: Callable[[], T]) -> T:
    try:
        return work()
    except ToolFailure as error:
        raise ToolError(str(error)) from error


def build_server(copilot: Copilot) -> MCPServer:
    server = MCPServer("cv-copilot", instructions=INSTRUCTIONS)

    @server.tool(annotations=_READ)
    def search_facts(
        query: Annotated[str, Field(min_length=1, max_length=2000)],
        limit: Annotated[int, Field(ge=1, le=20)] = 8,
    ) -> results.FactSearch:
        """Search the maintainer's verified facts by words and meaning. Free."""
        return _call(lambda: copilot.search_facts(query, limit))

    @server.tool(annotations=_WRITE)
    def add_credential(
        kind: Literal["course", "certification"],
        title: ShortText,
        organization: ShortText,
        completed_on: PartialDateText | None = None,
        expires_on: PartialDateText | None = None,
        in_progress: bool = False,
        language: Language = Language.EN,
        summary: Annotated[str, Field(min_length=1, max_length=500)] | None = None,
        technologies: Annotated[list[ShortText], Field(max_length=20)] | None = None,
        evidence: Annotated[str, Field(min_length=1, max_length=2000)] | None = None,
    ) -> results.CredentialProposal:
        """Propose a course or certification for the fact base. Free.

        Pass only what the maintainer told you: do not guess a date, an issuer or a technology.
        `title` and `organization` are written as on the certificate. `completed_on` (the issue date
        of a certification) and `expires_on` are written as 2025, 2025-06 or 2025-06-15, as
        precisely as known. `in_progress` is for a course that is not finished. `summary` says what
        it covered. `technologies` must include every technology that the title names. `evidence`
        is a link to the certificate, or the name of the document. `language` is the language of
        the CVs that will show it: use `es` only if the maintainer asks.

        It stays unverified, and no CV uses it, until the maintainer confirms it in a terminal.
        """
        return _call(
            lambda: copilot.add_credential(
                FactKind(kind),
                title=title,
                organization=organization,
                language=language,
                completed_on=completed_on,
                expires_on=expires_on,
                in_progress=in_progress,
                summary=summary,
                technologies=technologies or [],
                evidence=evidence,
            )
        )

    @server.tool(annotations=_PAID)
    def analyze_posting(
        text: Annotated[str, Field(max_length=MAX_TEXT)] | None = None,
        url: Annotated[str, Field(max_length=2000)] | None = None,
    ) -> results.AnalyzedPosting:
        """Store a job posting and extract its requirements. Calls a paid model, once per text.

        Give one of the two. `url` is the link of a posting on Greenhouse, Lever or Ashby, which the
        server reads itself. For any other site, `text` is the posting word for word, exactly as the
        maintainer gave it: do not summarize, translate or clean it up.
        """
        return _call(lambda: copilot.analyze_posting(text, url))

    @server.tool(annotations=_PAID)
    def coverage_report(posting_id: UUID, refresh: bool = False) -> results.CoverageReport:
        """Mark each requirement of an analyzed posting as covered, partial or gap.

        Returns the stored report if there is one. `refresh` calls the paid model again, which is
        useful after the facts changed.
        """
        return _call(lambda: copilot.coverage_report(posting_id, refresh))

    @server.tool(annotations=_PAID)
    def generate_cv(
        posting_id: UUID, language: Language = Language.EN, role: Role | None = None
    ) -> results.GenerateCV:
        """Generate a validated CV draft for an analyzed posting. Calls paid models.

        It can take more than one call: while the status is `running`, call it again with the same
        arguments. Use `es` only if the maintainer asks for Spanish. Without `role`, the title of
        the posting chooses it. `pdf` and `markdown` say where the files are.
        """
        return _call(lambda: copilot.generate_cv(posting_id, language, role))

    @server.tool(annotations=_READ)
    def validate_cv(
        cv_id: UUID, changes: Annotated[dict[int, LineText], Field(max_length=50)] | None = None
    ) -> results.Validation:
        """Check a CV against the facts as they are now, or try another text for some lines.

        `changes` maps the position of a line to a proposed text, to see whether the facts support
        it. Nothing is saved: a CV only changes by generating it again. Free.
        """
        return _call(lambda: copilot.validate_cv(cv_id, changes or {}))

    @server.tool(annotations=_WRITE)
    def record_application(
        cv_id: UUID,
        channel: Channel,
        applied_on: date | None = None,
        status: ApplicationStatus = ApplicationStatus.APPLIED,
        notes: Notes | None = None,
    ) -> results.Application:
        """Record that an approved CV was sent. Only when the maintainer says that they sent it."""
        return _call(
            lambda: copilot.record_application(
                cv_id, channel=channel, applied_on=applied_on, status=status, notes=notes
            )
        )

    @server.tool(annotations=_READ)
    def list_applications(
        statuses: list[ApplicationStatus] | None = None,
    ) -> results.Applications:
        """List the applications, the newest first, all of them or those with these statuses."""
        return _call(lambda: copilot.list_applications(statuses or []))

    @server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True))
    def update_application(
        application_id: UUID,
        status: ApplicationStatus | None = None,
        notes: Notes | None = None,
    ) -> results.UpdatedApplication:
        """Change the status or the notes of an application. New notes replace the stored ones."""
        return _call(lambda: copilot.update_application(application_id, status=status, notes=notes))

    return server
