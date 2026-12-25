"""Types shared by the CLI, the pipeline, the validators and the database (docs/spec.md, section 5).

Nothing here talks to the database or to a model, so the rules built on top can be tested as pure
functions. The database repeats the invariants of a fact as CHECK constraints: these types give the
readable error, the constraints are the last line of defense.
"""

import re
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, model_validator


class Language(StrEnum):
    EN = "en"
    ES = "es"


class FactKind(StrEnum):
    ACHIEVEMENT = "achievement"
    RESPONSIBILITY = "responsibility"
    PROJECT = "project"  # built outside a job
    EDUCATION = "education"
    CERTIFICATION = "certification"
    COURSE = "course"
    SPOKEN_LANGUAGE = "spoken_language"


WORK_KINDS = frozenset({FactKind.ACHIEVEMENT, FactKind.RESPONSIBILITY})
PRACTICE_KINDS = WORK_KINDS | {FactKind.PROJECT}
"""What somebody did, in a job or outside of one, as opposed to what they studied."""


class FactSource(StrEnum):
    IMPORT = "import"
    CLI = "cli"
    MCP = "mcp"


class DatePrecision(StrEnum):
    """How much of a fact's dates is known. A CV must not print more than this."""

    YEAR = "year"
    MONTH = "month"
    DAY = "day"


class Angle(StrEnum):
    BACKEND = "backend"
    CLOUD = "cloud"
    AI = "ai"
    FULL_STACK = "full_stack"
    ANY = "any"


class Role(StrEnum):
    """The kind of position that a headline and a summary are written for, and that a CV is
    adapted to."""

    SOFTWARE = "software"  # the general one, when a title names no other
    BACKEND = "backend"
    CLOUD = "cloud"
    AI = "ai"
    FULL_STACK = "full_stack"


class PostingSource(StrEnum):
    PASTED = "pasted"
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    ASHBY = "ashby"


class RequirementKind(StrEnum):
    MUST = "must"
    NICE = "nice"


class CoverageStatus(StrEnum):
    COVERED = "covered"
    PARTIAL = "partial"
    GAP = "gap"


class CVStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    SENT = "sent"


class Section(StrEnum):
    """Sections of a CV, in the order they are printed (docs/spec.md, section 6)."""

    HEADLINE = "headline"  # printed in the header, under the name
    SUMMARY = "summary"
    SKILLS = "skills"
    EXPERIENCE = "experience"
    PROJECTS = "projects"
    EDUCATION = "education"
    CREDENTIALS = "credentials"  # certifications and courses
    LANGUAGES = "languages"


MAX_LINE_ATTEMPTS = 3
"""The first draft plus two retries (docs/spec.md, section 6)."""


class SkillCategory(StrEnum):
    """The groups of the skills section, in the order they are printed."""

    LANGUAGES = "languages"
    BACKEND = "backend"
    FRONTEND = "frontend"
    DATABASES = "databases"
    CLOUD_DEVOPS = "cloud_devops"
    AI = "ai"


SKILL_SEPARATOR = ", "
"""Between the names of the skills line."""


class LineStatus(StrEnum):
    ACCEPTED = "accepted"
    DROPPED = "dropped"


class LineRule(StrEnum):
    """The rules of docs/spec.md, section 7, that can reject a line.

    Rule 6 is missing because it applies to a whole CV version, not to a line.
    """

    FACT_REFERENCE = "fact_reference"  # rule 1
    NUMBERS = "numbers"  # rule 2
    TECHNOLOGIES = "technologies"  # rule 3
    IDENTITY = "identity"  # rule 4: organizations, titles and dates
    MEANING = "meaning"  # rule 5
    VARIANT_REFERENCE = "variant_reference"  # rule 7
    LOST_DETAILS = "lost_details"  # rule 8


class ApplicationStatus(StrEnum):
    APPLIED = "applied"
    INTERVIEWING = "interviewing"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class MetricKind(StrEnum):
    PERCENTAGE = "percentage"
    AMOUNT = "amount"
    COUNT = "count"
    DURATION = "duration"


class DurationUnit(StrEnum):
    MILLISECOND = "millisecond"
    SECOND = "second"
    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


class EvidenceKind(StrEnum):
    LINK = "link"
    REPOSITORY = "repository"
    DOCUMENT = "document"


NonEmptyStr = Annotated[str, Field(min_length=1)]

_http_url: TypeAdapter[HttpUrl] = TypeAdapter(HttpUrl)


class DomainModel(BaseModel):
    """Immutable, and strict about unknown fields so a typo in an import file is an error."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, from_attributes=True, str_strip_whitespace=True
    )


class Metric(DomainModel):
    """A number that a fact supports. "From 800 ms to 200 ms" is two metrics."""

    kind: MetricKind
    value: Annotated[Decimal, Field(ge=0)]
    unit: NonEmptyStr | None = None
    """Currency code for an amount, `DurationUnit` for a duration, what is counted for a count."""
    label: NonEmptyStr
    """What was measured, for example "p95 latency reduction"."""

    @model_validator(mode="after")
    def _unit_matches_kind(self) -> Self:
        match self.kind:
            case MetricKind.PERCENTAGE:
                if self.unit is not None:
                    raise ValueError("a percentage has no unit")
            case MetricKind.AMOUNT:
                if self.unit is None or not re.fullmatch(r"[A-Z]{3}", self.unit):
                    raise ValueError("an amount needs a currency code as its unit, such as USD")
            case MetricKind.DURATION:
                if self.unit not in set(DurationUnit):
                    raise ValueError(f"a duration needs one of these units: {[*DurationUnit]}")
            case MetricKind.COUNT:
                pass
        return self


class Evidence(DomainModel):
    kind: EvidenceKind
    reference: NonEmptyStr
    """URL of the link or repository, or the name of the document."""
    note: NonEmptyStr | None = None

    @model_validator(mode="after")
    def _reference_is_a_url_unless_document(self) -> Self:
        if self.kind is not EvidenceKind.DOCUMENT:
            _http_url.validate_python(self.reference)
        return self


class ProfileLink(DomainModel):
    label: NonEmptyStr
    url: HttpUrl


class Contact(DomainModel):
    """The header of a CV: one row of `profile`. It must never be part of a prompt."""

    full_name: NonEmptyStr
    email: NonEmptyStr
    phone: NonEmptyStr | None = None
    location: NonEmptyStr | None = None
    links: tuple[ProfileLink, ...] = ()


class Technology(DomainModel):
    name: NonEmptyStr
    aliases: tuple[NonEmptyStr, ...] = ()
    category: SkillCategory | None = None
    """The group of the skills section, when the maintainer chose one. Without it, the usual one
    for the name is used (copilot.skill_categories)."""


class FactInput(DomainModel):
    """A fact as it is proposed, before it is stored and verified."""

    kind: FactKind
    language: Language
    organization: NonEmptyStr | None = None
    """Employer, school or issuer. Optional for a project."""
    title: NonEmptyStr | None = None
    """Job title, or the name of the project, degree, certificate, course or language."""
    start_date: date | None = None
    end_date: date | None = None
    expires_on: date | None = None
    date_precision: DatePrecision | None = None
    """Precision of the least precise date. The unknown part of every date is set to 1."""
    summary: NonEmptyStr
    context: NonEmptyStr | None = None
    metrics: tuple[Metric, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    technologies: tuple[Technology, ...] = ()
    highlight: bool = False
    """One of the strengths that the maintainer wants to show first. It claims nothing."""

    @model_validator(mode="after")
    def _dates_and_names_match_kind(self) -> Self:
        # Same rules as the CHECK constraints of the `facts` table (copilot.db.models.Fact).
        dates = [d for d in (self.start_date, self.end_date, self.expires_on) if d is not None]
        if (self.date_precision is None) != (not dates):
            raise ValueError("date_precision goes with the dates: set both or neither")
        if self.date_precision in (DatePrecision.YEAR, DatePrecision.MONTH):
            if any(d.day != 1 for d in dates):
                raise ValueError("the day is not known at this date_precision: use day 1")
            if self.date_precision is DatePrecision.YEAR and any(d.month != 1 for d in dates):
                raise ValueError("the month is not known at this date_precision: use January")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date is before start_date")
        if self.end_date and self.expires_on and self.expires_on < self.end_date:
            raise ValueError("expires_on is before end_date")

        if self.kind in PRACTICE_KINDS and self.start_date is None:
            name = "work" if self.kind in WORK_KINDS else "a project"
            raise ValueError(f"{name} needs a start_date: without dates it would read as current")
        if self.kind not in WORK_KINDS and self.title is None:
            raise ValueError(f"a fact of kind {self.kind} needs a title")
        if self.kind is FactKind.CERTIFICATION:
            if self.end_date is None:
                raise ValueError("a certification needs its issue date in end_date")
        elif self.expires_on is not None:
            raise ValueError("only a certification can have expires_on")
        if self.kind is FactKind.SPOKEN_LANGUAGE and (dates or self.organization is not None):
            raise ValueError("a spoken language has no dates and no organization")
        if self.highlight and self.kind not in PRACTICE_KINDS:
            raise ValueError("only work and projects can be highlighted")
        return self


class Fact(FactInput):
    """A stored fact."""

    id: UUID
    source: FactSource
    verified_at: datetime | None


class FactVariantInput(DomainModel):
    language: Language
    angle: Angle
    title: NonEmptyStr | None = None
    """Localized title, only when it differs from the title of the fact."""
    text: NonEmptyStr


class FactVariant(FactVariantInput):
    """A stored variant."""

    id: UUID
    fact_id: UUID
    approved_at: datetime | None


type WrittenSection = Literal[Section.HEADLINE, Section.SUMMARY]
"""The sections whose text the maintainer writes, one for each role."""


class RoleTextInput(DomainModel):
    """A headline or a summary: what a CV for one role says about the person.

    The maintainer writes it, and no model changes it.
    """

    section: WrittenSection
    role: Role
    language: Language
    text: NonEmptyStr
    fact_ids: Annotated[tuple[UUID, ...], Field(min_length=1)]
    """The facts it rests on, in the order of their IDs."""


class RoleText(RoleTextInput):
    """A stored headline or summary."""

    id: UUID
    approved_at: datetime | None


class Requirement(DomainModel):
    """Something that a posting asks the candidate to have."""

    kind: RequirementKind
    text: NonEmptyStr
    """Copied from the posting, in its language."""
    technologies: tuple[NonEmptyStr, ...]
    """Technologies that `text` names, spelled as the posting does."""


class PostingRequirement(Requirement):
    """A stored requirement."""

    id: UUID


class RequirementCoverage(DomainModel):
    """How well the facts support a requirement."""

    requirement_id: UUID
    status: CoverageStatus
    rationale: NonEmptyStr
    fact_ids: tuple[UUID, ...] = ()

    @model_validator(mode="after")
    def _only_a_gap_has_no_facts(self) -> Self:
        if (self.status is CoverageStatus.GAP) != (not self.fact_ids):
            raise ValueError("a gap has no facts, and any other status needs at least one")
        return self


class PostingAnalysis(DomainModel):
    """What a posting says. Every value is copied from it, or null if it does not say it."""

    company: NonEmptyStr | None
    title: NonEmptyStr | None
    seniority: NonEmptyStr | None
    location: NonEmptyStr | None
    requirements: tuple[Requirement, ...]


class DraftLine(DomainModel):
    """One CV line and what it claims to be based on.

    `fact_ids` can be empty here so that rule 1 can reject the line instead of crashing on it.
    """

    section: NonEmptyStr
    """A `Section` when the line goes in a CV. Checking a variant uses other values."""
    text: NonEmptyStr
    fact_ids: tuple[UUID, ...]
    variant_ids: tuple[UUID, ...] = ()


class Rejection(DomainModel):
    """Why a line was rejected."""

    rule: LineRule
    reason: NonEmptyStr
