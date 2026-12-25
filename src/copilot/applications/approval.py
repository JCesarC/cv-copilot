"""Approve a CV after reviewing its diff against the base CV (docs/spec.md, section 7, rule 6)."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from copilot.applications.diff import Change, CVDiff, compare, describe_diff
from copilot.db import models
from copilot.domain import (
    Contact,
    CVStatus,
    DraftLine,
    Fact,
    FactVariant,
    LineStatus,
    PostingRequirement,
    RoleText,
    Technology,
)
from copilot.pipeline.graph import known_technologies
from copilot.render import Template, build_document, render_markdown, render_pdf
from copilot.validation import validate_cv_line


class CVApprovalError(Exception):
    """The CV cannot be approved."""


@dataclass(frozen=True)
class CVReview:
    """What the maintainer reads before deciding."""

    cv: models.CVVersion
    posting: models.Posting
    base_cv: models.BaseCV | None
    diff: CVDiff
    rewritten: tuple[tuple[str, str], ...]
    """Lines that differ from their approved text, after that text."""
    pdf_path: Path
    pdf_written: bool
    """Whether the file in the folder was missing or different, and had to be written again."""


def approve_cv(
    session: Session,
    cv_id: UUID,
    *,
    output: Path,
    confirm: Callable[[CVReview], bool],
    now: datetime,
) -> bool:
    """Check the CV again, show it and ask. The caller commits.

    The facts can change between generating a CV and approving it, so a draft is only as good as its
    last check. Returns whether the maintainer said yes.
    """
    row = session.get(models.CVVersion, cv_id)
    if row is None:
        raise CVApprovalError(f"there is no CV {cv_id}")
    if row.status is not CVStatus.DRAFT:
        raise CVApprovalError(f"CV {cv_id} is already {row.status}")

    posting = session.get_one(models.Posting, row.posting_id)
    lines = [line for _, line in _accepted_lines(session, cv_id)]
    facts, variants = _load_cited(session, lines)
    if problems := _check_again(session, row, posting, lines, facts, variants):
        raise _outdated(row, problems)

    contact = Contact.model_validate(session.scalars(select(models.Profile)).one())
    document = build_document(
        lines,
        facts,
        language=row.language,
        variants=variants,
        technologies=_stored_technologies(session),
    )
    if render_markdown(document, contact) != row.markdown:
        # The rules read the lines. The titles, dates and contact details are printed around them.
        changed = "a title, a date, a skill group or a contact detail"
        raise _outdated(row, [f"{changed} has changed since then"])
    pdf_path, pdf_written = _write_pdf(
        output, row, render_pdf(document, contact, Template(row.template))
    )

    # The active one, and not the one of the day when the CV was generated: it is what the
    # maintainer has in mind today.
    base_cv = session.scalars(
        select(models.BaseCV).where(models.BaseCV.language == row.language, models.BaseCV.is_active)
    ).one_or_none()
    review = CVReview(
        cv=row,
        posting=posting,
        base_cv=base_cv,
        diff=compare(base_cv.markdown if base_cv else None, row.markdown),
        rewritten=_rewritten(lines, variants),
        pdf_path=pdf_path,
        pdf_written=pdf_written,
    )
    if not confirm(review):
        return False
    row.status = CVStatus.APPROVED
    row.approved_at = now
    row.base_cv_id = base_cv.id if base_cv else None
    return True


def check_cv(
    session: Session, row: models.CVVersion, changes: Mapping[int, str] | None = None
) -> list[str]:
    """What rules 1 to 4 and 7 find in a stored CV today. Nothing is changed.

    `changes` tries another text for the line at a position, which keeps its facts and variants.
    """
    posting = session.get_one(models.Posting, row.posting_id)
    changes = changes or {}
    lines = _accepted_lines(session, row.id)
    if unknown := sorted(changes.keys() - {position for position, _ in lines}):
        listed = ", ".join(map(str, unknown))
        raise CVApprovalError(f"CV {row.id} has no line at position {listed}")
    drafts = [
        line.model_copy(update={"text": changes[position]}) if position in changes else line
        for position, line in lines
    ]
    facts, variants = _load_cited(session, drafts)
    return _check_again(session, row, posting, drafts, facts, variants)


def _stored_technologies(session: Session) -> list[Technology]:
    return [Technology.model_validate(row) for row in session.scalars(select(models.Technology))]


def _accepted_lines(session: Session, cv_id: UUID) -> list[tuple[int, DraftLine]]:
    rows = session.scalars(
        select(models.CVLine)
        .where(models.CVLine.cv_version_id == cv_id, models.CVLine.status == LineStatus.ACCEPTED)
        .order_by(models.CVLine.position)
    )
    # An accepted line always has a position.
    return [
        (row.position or 0, DraftLine.model_validate(row, from_attributes=True, extra="ignore"))
        for row in rows
    ]


def _load_cited(
    session: Session, lines: Sequence[DraftLine]
) -> tuple[list[Fact], list[FactVariant]]:
    """The facts of the lines as they are now, with all their variants, approved or not."""
    rows = session.scalars(
        select(models.Fact)
        .where(models.Fact.id.in_({fact_id for line in lines for fact_id in line.fact_ids}))
        .options(selectinload(models.Fact.technologies), selectinload(models.Fact.variants))
    ).all()
    return (
        [Fact.model_validate(row) for row in rows],
        [FactVariant.model_validate(variant) for row in rows for variant in row.variants],
    )


def _check_again(
    session: Session,
    row: models.CVVersion,
    posting: models.Posting,
    lines: Sequence[DraftLine],
    facts: Sequence[Fact],
    variants: Sequence[FactVariant],
) -> list[str]:
    """Apply the deterministic rules to every line, with the facts as they are now.

    The judge does not read them again. An edited fact or text loses its approval, so an approval
    that is older than the CV means that nothing has changed since the judge accepted the line.
    """
    known = known_technologies(
        _stored_technologies(session),
        [PostingRequirement.model_validate(item) for item in posting.requirements],
    )
    role_texts = [
        RoleText.model_validate(item)
        for item in session.scalars(
            select(models.RoleText)
            .where(models.RoleText.language == row.language)
            .order_by(models.RoleText.approved_at)
        )
    ]
    problems = []
    for line in lines:
        # The CV does not store its role, but the text and its facts say which one it was. Two roles
        # can share them, so the one approved first is taken: it says whether this CV is older.
        role_text = next(
            (
                item
                for item in role_texts
                if (item.section, item.text) == (line.section, line.text)
                and set(item.fact_ids) == set(line.fact_ids)
            ),
            None,
        )
        rejections = validate_cv_line(
            line,
            facts,
            known_technologies=known,
            variants=variants,
            language=row.language,
            role_text=role_text,
        )
        problems += [f"{line.text}\n      {item.rule}: {item.reason}" for item in rejections]
        cited = [role_text] if role_text else [v for v in variants if v.id in line.variant_ids]
        if any(item.approved_at and item.approved_at > row.created_at for item in cited):
            problems.append(f"{line.text}\n      its text or its facts were edited after that")
    return problems


def _outdated(row: models.CVVersion, problems: Sequence[str]) -> CVApprovalError:
    listed = "\n".join(f"  - {problem}" for problem in problems)
    return CVApprovalError(
        f"your facts no longer support this CV as it was generated:\n{listed}\n"
        f"Generate it again: copilot generate {row.posting_id}"
    )


def _write_pdf(output: Path, row: models.CVVersion, pdf: bytes) -> tuple[Path, bool]:
    """Leave in the folder the PDF of exactly these lines. Returns its path and if it was written.

    The same CV always gives the same bytes. Other ones mean that the file was edited, or that it
    comes from an older version of the template, and neither is what is being approved.
    """
    path = output / (row.pdf_key or f"{row.id}.pdf")
    try:
        outdated = not path.exists() or path.read_bytes() != pdf
        if outdated:
            output.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pdf)
    except OSError as error:
        raise CVApprovalError(f"cannot write the PDF: {error}") from error
    return path, outdated


def _rewritten(
    lines: Sequence[DraftLine], variants: Sequence[FactVariant]
) -> tuple[tuple[str, str], ...]:
    texts = {variant.id: " ".join(variant.text.split()) for variant in variants}
    return tuple(
        (approved, line.text)
        for line in lines
        if line.variant_ids
        and (approved := " / ".join(texts[id_] for id_ in line.variant_ids)) != line.text
    )


def describe_review(review: CVReview) -> Iterator[str]:
    posting, diff = review.posting, review.diff
    name = " at ".join(part for part in (posting.title, posting.company) if part)
    yield f"CV {review.cv.id} for {name or f'posting {posting.id}'}"
    yield f"  PDF: {review.pdf_path}"
    if review.pdf_written:
        yield "       Written again, because the file was missing or different"
    yield ""
    if review.base_cv is None:
        yield f"There is no base CV in '{review.cv.language}', so every line is shown as new (+)."
    else:
        yield (
            f"COMPARED WITH YOUR BASE CV: {diff.count(Change.SAME)} equal (=),"
            f" {diff.count(Change.CHANGED)} changed (~), {diff.count(Change.NEW)} new (+),"
            f" {len(diff.left_out)} left out (-)"
        )
    yield from describe_diff(diff)
    if review.rewritten:
        yield ""
        yield f"REWRITTEN, compared with the text you approved ({len(review.rewritten)})"
        for approved, text in review.rewritten:
            yield f"  - {approved}"
            yield f"  + {text}"
