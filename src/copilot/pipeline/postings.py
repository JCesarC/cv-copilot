"""Store analyzed postings and show them to the maintainer."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.domain import PostingAnalysis, PostingSource, RequirementKind
from copilot.pipeline import job_boards
from copilot.pipeline.analysis import AnalysisResult, find_excerpt
from copilot.pipeline.job_boards import FetchedPosting

Analyze = Callable[[str], AnalysisResult]
"""The paid call that reads the text of a posting."""


@dataclass(frozen=True)
class StoredPosting:
    row: models.Posting
    already_analyzed: bool
    discarded: tuple[str, ...] = ()
    """What the model returned and the posting does not say."""


def analyzed_text(
    session: Session,
    text: str,
    analyze: Analyze,
    *,
    again: bool = False,
    fetched: FetchedPosting | None = None,
) -> StoredPosting:
    """The stored analysis of this text, or a new one. The caller commits."""
    if not again and (row := find_posting(session, text)):
        return StoredPosting(row, already_analyzed=True)
    result = analyze(text)
    row = store_posting(session, text, result.analysis, fetched)
    return StoredPosting(row, already_analyzed=False, discarded=result.discarded)


def analyzed_url(
    session: Session, url: str, analyze: Analyze, *, again: bool = False
) -> StoredPosting:
    """The posting of a link, read from its job board unless it is stored. The caller commits.

    A stored link is not read again, so it still works after the company closes the posting.
    """
    link = job_boards.parse_posting_url(url)
    if not again and (row := _find_url(session, link.url)):
        return StoredPosting(row, already_analyzed=True)
    fetched = job_boards.fetch_posting(link)
    return analyzed_text(session, fetched.text, analyze, again=again, fetched=fetched)


def find_posting(session: Session, text: str) -> models.Posting | None:
    """The latest analysis of exactly this text."""
    return session.scalars(
        select(models.Posting)
        .where(models.Posting.raw_text == text)
        .order_by(models.Posting.fetched_at.desc())
        .limit(1)
    ).one_or_none()


def _find_url(session: Session, url: str) -> models.Posting | None:
    return session.scalars(
        select(models.Posting)
        .where(models.Posting.url == url)
        .order_by(models.Posting.fetched_at.desc())
        .limit(1)
    ).one_or_none()


def store_posting(
    session: Session,
    text: str,
    analysis: PostingAnalysis,
    fetched: FetchedPosting | None = None,
) -> models.Posting:
    """Add a posting with its requirements, pasted unless it was fetched. The caller commits.

    What a job board states by itself wins over what the model read in the text.
    """
    posting = models.Posting(
        source=fetched.source if fetched else PostingSource.PASTED,
        url=fetched.url if fetched else None,
        company=(fetched and fetched.company) or analysis.company,
        title=(fetched and fetched.title) or analysis.title,
        seniority=analysis.seniority,
        location=(fetched and fetched.location) or analysis.location,
        raw_text=text,
        requirements=[
            models.Requirement(
                kind=requirement.kind,
                text=requirement.text,
                technologies=list(requirement.technologies),
            )
            for requirement in analysis.requirements
        ],
    )
    session.add(posting)
    session.flush()
    return posting


def requirements_in_order(posting: models.Posting) -> list[models.Requirement]:
    """The rows have no order of their own. Their texts are excerpts, so the posting gives it."""
    return sorted(
        posting.requirements, key=lambda row: find_excerpt(row.text, posting.raw_text) or 0
    )


def describe_posting(posting: models.Posting) -> Iterator[str]:
    yield f"POSTING {posting.id}"
    for name in ("title", "company", "seniority", "location"):
        yield f"  {name}: {getattr(posting, name) or '(not stated)'}"

    if posting.url:
        yield f"  url: {posting.url}"

    requirements = requirements_in_order(posting)
    for kind, header in ((RequirementKind.MUST, "MUST"), (RequirementKind.NICE, "NICE TO HAVE")):
        rows = [row for row in requirements if row.kind is kind]
        if rows:
            yield ""
            yield f"{header} ({len(rows)})"
        for row in rows:
            technologies = f"  [{', '.join(row.technologies)}]" if row.technologies else ""
            yield f"  - {row.text}{technologies}"
