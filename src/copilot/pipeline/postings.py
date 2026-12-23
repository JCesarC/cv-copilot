"""Store analyzed postings and show them to the maintainer."""

from collections.abc import Iterator

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.domain import PostingAnalysis, PostingSource, RequirementKind
from copilot.pipeline.analysis import find_excerpt


def find_posting(session: Session, text: str) -> models.Posting | None:
    """The latest analysis of exactly this text."""
    return session.scalars(
        select(models.Posting)
        .where(models.Posting.raw_text == text)
        .order_by(models.Posting.fetched_at.desc())
        .limit(1)
    ).one_or_none()


def store_posting(session: Session, text: str, analysis: PostingAnalysis) -> models.Posting:
    """Add a pasted posting with its requirements. The caller commits."""
    posting = models.Posting(
        source=PostingSource.PASTED,
        company=analysis.company,
        title=analysis.title,
        seniority=analysis.seniority,
        location=analysis.location,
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

    requirements = requirements_in_order(posting)
    for kind, header in ((RequirementKind.MUST, "MUST"), (RequirementKind.NICE, "NICE TO HAVE")):
        rows = [row for row in requirements if row.kind is kind]
        if rows:
            yield ""
            yield f"{header} ({len(rows)})"
        for row in rows:
            technologies = f"  [{', '.join(row.technologies)}]" if row.technologies else ""
            yield f"  - {row.text}{technologies}"
