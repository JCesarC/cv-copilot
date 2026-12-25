"""What the tools return. A field that is not here cannot leave the machine through a tool."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel

from copilot.domain import (
    ApplicationStatus,
    CoverageStatus,
    FactKind,
    Language,
    Metric,
    RequirementKind,
    Role,
)


class FoundFact(BaseModel):
    """A verified fact, without its evidence."""

    id: UUID
    kind: FactKind
    organization: str | None
    title: str | None
    start_date: date | None
    end_date: date | None
    summary: str
    context: str | None
    metrics: list[Metric]
    technologies: list[str]


class FactSearch(BaseModel):
    facts: list[FoundFact]
    note: str = "Ordered by relevance. Being listed does not mean that a fact supports the query."


class CredentialProposal(BaseModel):
    """A course or certification that waits for the maintainer. Its evidence is left out."""

    fact_id: UUID
    kind: FactKind
    title: str
    organization: str
    language: Language
    completed_on: str | None
    """With no more precision than it was given. None for a course that is in progress."""
    expires_on: str | None
    summary: str
    technologies: list[str]
    cv_line: str
    """What a CV will show, with its dates, once it is verified."""
    already_proposed: bool
    status: str = "unverified"
    next_step: str


class PostingRequirementResult(BaseModel):
    kind: RequirementKind
    text: str
    technologies: list[str]


class AnalyzedPosting(BaseModel):
    posting_id: UUID
    title: str | None
    company: str | None
    seniority: str | None
    location: str | None
    requirements: list[PostingRequirementResult]
    already_analyzed: bool
    discarded: list[str]
    """What the model returned and the posting does not say."""


class CoveredRequirement(BaseModel):
    kind: RequirementKind
    requirement: str
    status: CoverageStatus
    rationale: str
    facts: list[str]
    """Summaries of the facts that support it."""


class CoverageReport(BaseModel):
    posting_id: UUID
    covered: int
    partial: int
    gap: int
    requirements: list[CoveredRequirement]


class Line(BaseModel):
    position: int
    section: str
    text: str
    under: str | None
    """The job, project or school that the line is printed under."""
    fact_ids: list[UUID]


class Rewrite(BaseModel):
    approved: str
    used: str
    why: str


class DroppedLine(BaseModel):
    text: str
    why: str


class GeneratedResult(BaseModel):
    cv_id: UUID
    role: Role
    language: Language
    headline_note: str | None
    """Why the CV has no headline, or null if it has one."""
    summary_note: str | None
    """Why the CV has no summary, or null if it has one."""
    uncategorized_skills: list[str]
    """Skills printed under "Other" until the maintainer gives them a group in the profile file."""
    coverage: CoverageReport
    lines: list[Line]
    rewritten: list[Rewrite]
    dropped: list[DroppedLine]
    without_approved_text: list[str]
    left_out: list[str]
    pdf: str
    markdown: str
    next_step: str


class GenerateCV(BaseModel):
    status: str
    """`ready` or `running`."""
    message: str
    cv: GeneratedResult | None = None


class Validation(BaseModel):
    cv_id: UUID
    passed: bool
    problems: list[str]
    checked: str = (
        "Numbers, technologies, names, dates and approved wording against the facts as they are now"
        " (rules 1 to 4 and 7). The judge was not asked, and nothing was saved."
    )


class Application(BaseModel):
    application_id: UUID
    cv_id: UUID
    title: str | None
    company: str | None
    applied_on: date
    channel: str
    status: ApplicationStatus
    notes: str | None


class Applications(BaseModel):
    applications: list[Application]


class UpdatedApplication(BaseModel):
    application: Application
    changes: list[str]
