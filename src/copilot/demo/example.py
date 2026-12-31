"""One finished run, as the open demo shows it (docs/adr/0026).

It is built from the result in memory, because the database does not keep the texts that the checks
rejected before a line was accepted. No text is changed, and it has no contact details and no
evidence of the facts.
"""

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Literal, NamedTuple
from uuid import UUID

from copilot.domain import (
    CoverageStatus,
    DomainModel,
    Fact,
    FactKind,
    Language,
    PostingRequirement,
    Rejection,
    RequirementKind,
    Role,
    Section,
)
from copilot.pipeline.graph import LineProgress, TailoringResult
from copilot.render.periods import format_period


class ExamplePosting(DomainModel):
    title: str | None
    company: str | None
    text: str


class ExampleRequirement(DomainModel):
    """A requirement of the posting and how well the facts support it."""

    kind: RequirementKind
    text: str
    technologies: tuple[str, ...]
    status: CoverageStatus
    rationale: str
    fact_ids: tuple[UUID, ...]


class ExampleFact(DomainModel):
    id: UUID
    kind: FactKind
    summary: str
    title: str | None
    organization: str | None
    period: str | None
    """The dates as the CV prints them."""


class RejectedDraft(DomainModel):
    text: str
    rejections: tuple[Rejection, ...]


class ExampleLine(DomainModel):
    section: Section
    text: str
    """The accepted text, or the last one that was tried if the line was dropped."""
    approved_text: str
    fact_ids: tuple[UUID, ...]
    variant_ids: tuple[UUID, ...]
    rejected: tuple[RejectedDraft, ...]
    """In the order of the run. The approved text goes last if it could not come back at the end."""


class RunInfo(DomainModel):
    recorded_at: datetime
    commit: str
    models: tuple[str, ...]
    seconds: int
    """How long the real run took."""


class Example(DomainModel):
    schema_version: Literal[1] = 1
    id: str
    profile: str
    role: Role
    language: Language
    run: RunInfo
    posting: ExamplePosting
    requirements: tuple[ExampleRequirement, ...]
    lines: tuple[ExampleLine, ...]
    """The accepted ones, in the order that the PDF prints them."""
    dropped: tuple[ExampleLine, ...]
    facts: tuple[ExampleFact, ...]
    """Only the ones that a requirement or a line cites."""


def build_example(
    result: TailoringResult,
    *,
    id: str,
    profile: str,
    posting: ExamplePosting,
    requirements: Sequence[PostingRequirement],
    facts: Sequence[Fact],
    role: Role,
    language: Language,
    run: RunInfo,
) -> Example:
    coverage = {item.requirement_id: item for item in result.coverage}
    covered = tuple(
        ExampleRequirement(
            kind=requirement.kind,
            text=requirement.text,
            technologies=requirement.technologies,
            status=coverage[requirement.id].status,
            rationale=coverage[requirement.id].rationale,
            fact_ids=coverage[requirement.id].fact_ids,
        )
        for requirement in requirements
    )
    printed = _as_printed(result.accepted, {fact.id: fact for fact in facts}, language)
    lines = tuple(_line(line) for line in printed)
    dropped = tuple(_line(line) for line in result.dropped)
    cited = {fact_id for requirement in covered for fact_id in requirement.fact_ids}
    cited.update(fact_id for line in (*lines, *dropped) for fact_id in line.fact_ids)
    return Example(
        id=id,
        profile=profile,
        role=role,
        language=language,
        run=run,
        posting=posting,
        requirements=covered,
        lines=lines,
        dropped=dropped,
        facts=tuple(
            ExampleFact(
                id=fact.id,
                kind=fact.kind,
                summary=fact.summary,
                title=fact.title,
                organization=fact.organization,
                period=format_period(fact, language),
            )
            for fact in facts
            if fact.id in cited
        ),
    )


def _line(line: LineProgress) -> ExampleLine:
    rejected = [
        RejectedDraft(text=failure.text, rejections=failure.rejections) for failure in line.failures
    ]
    if line.refused:
        # The approved text was tried again to replace a shorter one, and it is not in `failures`.
        rejected.append(RejectedDraft(text=line.plan.source, rejections=line.refused))
    return ExampleLine(
        section=line.plan.section,
        text=line.text,
        approved_text=line.plan.source,
        fact_ids=line.plan.fact_ids,
        variant_ids=line.plan.variant_ids,
        rejected=tuple(rejected),
    )


class _Job(NamedTuple):
    """What tells one job from another in the PDF. The dates go first, to sort by them."""

    end: date
    start: date
    title: str | None
    organization: str | None
    period: str | None


def _as_printed(
    lines: Sequence[LineProgress], facts: Mapping[UUID, Fact], language: Language
) -> list[LineProgress]:
    """Put the current or latest job first, as `_entries` of `copilot.render.document` does.

    The lines of one job keep their order, and the other sections do not change.
    """
    jobs: dict[_Job, list[LineProgress]] = {}
    for line in lines:
        if line.plan.section is Section.EXPERIENCE:
            fact = facts[line.plan.fact_ids[0]]
            job = _Job(
                end=(fact.end_date or date.max).replace(day=1),
                start=(fact.start_date or date.min).replace(day=1),
                title=fact.title,
                organization=fact.organization,
                period=format_period(fact, language),
            )
            jobs.setdefault(job, []).append(line)
    latest_first = sorted(jobs, key=lambda job: (job.end, job.start), reverse=True)
    experience = (line for job in latest_first for line in jobs[job])
    return [next(experience) if line.plan.section is Section.EXPERIENCE else line for line in lines]
