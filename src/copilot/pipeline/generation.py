"""Generate the CV for an analyzed posting: load the facts, run the graph, render and store."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from uuid import UUID, uuid4

from anthropic import Anthropic
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from copilot.db import models
from copilot.domain import (
    SKILL_SEPARATOR,
    Contact,
    CoverageStatus,
    CVStatus,
    DraftLine,
    Fact,
    FactVariant,
    Language,
    LineStatus,
    PostingRequirement,
    Rejection,
    RequirementCoverage,
    Role,
    RoleText,
    Section,
    Technology,
)
from copilot.facts.technologies import load_known_technologies
from copilot.pipeline.coverage import Candidates, assess_coverage
from copilot.pipeline.graph import LineProgress, TailoringInput, TailoringResult, tailor
from copilot.pipeline.postings import requirements_in_order
from copilot.pipeline.roles import role_from_title
from copilot.render import (
    CVDocument,
    Template,
    build_document,
    count_pages,
    render_markdown,
    render_pdf,
)
from copilot.retrieval import Embedder, retrieve_facts
from copilot.skill_categories import category_lookup

CANDIDATES_PER_REQUIREMENT = 8


class GenerationError(Exception):
    """There is no CV. The message says what the maintainer can do."""


@dataclass(frozen=True)
class GeneratedCV:
    row: models.CVVersion
    requirements: tuple[PostingRequirement, ...]
    result: TailoringResult
    given: TailoringInput
    """What the pipeline received, to check the result again."""
    facts: tuple[Fact, ...]
    role: Role
    unavailable_headline: str | None
    """Why there was no headline to use, or None if there was one."""
    unavailable_summary: str | None
    """The same for the summary."""
    uncategorized_skills: tuple[str, ...]
    """Skills of the CV that are printed under "Other", for lack of a group."""
    pdf_path: Path
    markdown_path: Path


def generate_cv(
    session: Session,
    client: Anthropic,
    embedder: Embedder,
    posting: models.Posting,
    *,
    language: Language,
    template: Template,
    output: Path,
    now: datetime,
    role: Role | None = None,
) -> GeneratedCV:
    """Write the files and add the rows. The caller commits.

    `role` chooses the headline, the summary and the phrasing of each fact. Without it, the title of
    the posting does.
    Nothing is stored for a CV that could not be completed, whatever the reason.
    """
    # Everything that can be checked without paying for a model call goes first.
    contact = _load_contact(session)
    facts, variants = load_facts(session, language)
    role = role or role_from_title(posting.title)
    headline, unavailable_headline = load_role_text(session, Section.HEADLINE, role, language)
    summary, unavailable_summary = load_role_text(session, Section.SUMMARY, role, language)
    requirements = requirements_in_order(posting)
    if not requirements:
        raise GenerationError("the posting has no requirements. Analyze it again")
    try:
        output.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise GenerationError(f"cannot write to {output}: {error}") from error

    technologies = tuple(load_known_technologies(session))

    def lay_out(lines: Sequence[DraftLine]) -> CVDocument:
        return build_document(
            lines, facts, language=language, variants=variants, technologies=technologies
        )

    given = TailoringInput(
        requirements=tuple(PostingRequirement.model_validate(row) for row in requirements),
        candidates=_find_candidates(session, embedder, requirements),
        facts=facts,
        variants=variants,
        technologies=technologies,
        language=language,
        role=role,
        count_pages=lambda lines: count_pages(lay_out(lines), contact, template),
        today=now.date(),
        headline=headline,
        summary=summary,
    )
    result = tailor(client, given)
    if not any(line.plan.section is Section.EXPERIENCE for line in result.accepted):
        reasons = "\n".join(_describe_dropped(result.dropped))
        raise GenerationError(f"no line about work experience passed the checks\n{reasons}")

    document = lay_out([line.line for line in result.accepted])
    markdown = render_markdown(document, contact)
    pdf = render_pdf(document, contact, template)

    _store_coverage(session, result.coverage, given.candidates)
    row = _store_cv(
        session, posting, result, language=language, template=template, markdown=markdown, now=now
    )
    pdf_path, markdown_path = output / f"{row.id}.pdf", output / f"{row.id}.md"
    try:
        pdf_path.write_bytes(pdf)
        markdown_path.write_text(markdown, encoding="utf-8")
    except OSError as error:
        raise GenerationError(f"cannot write the CV: {error}") from error
    return GeneratedCV(
        row=row,
        requirements=given.requirements,
        result=result,
        given=given,
        facts=facts,
        role=role,
        unavailable_headline=unavailable_headline,
        unavailable_summary=unavailable_summary,
        uncategorized_skills=_uncategorized_skills(result, technologies),
        pdf_path=pdf_path,
        markdown_path=markdown_path,
    )


def _uncategorized_skills(
    result: TailoringResult, technologies: Sequence[Technology]
) -> tuple[str, ...]:
    category_of = category_lookup(technologies)
    return tuple(
        name
        for line in result.accepted
        if line.plan.section is Section.SKILLS
        for name in line.text.split(SKILL_SEPARATOR)
        if category_of(name) is None
    )


def report_coverage(
    session: Session,
    client: Anthropic,
    embedder: Embedder,
    posting: models.Posting,
    *,
    today: date,
    refresh: bool = False,
) -> tuple[RequirementCoverage, ...]:
    """The stored coverage of the posting, in its order, or a new one. The caller commits.

    The model is only asked when there is none for every requirement, or with `refresh`, which is
    how the maintainer sees the effect of facts that changed since the last time.
    """
    requirements = requirements_in_order(posting)
    if not requirements:
        raise GenerationError("the posting has no requirements. Analyze it again")
    if not refresh and (stored := stored_coverage(session, requirements)):
        return stored
    facts = _load_verified_facts(session)[0]
    candidates = _find_candidates(session, embedder, requirements)
    asked = tuple(PostingRequirement.model_validate(row) for row in requirements)
    coverage = assess_coverage(client, asked, facts, candidates, today=today)
    _store_coverage(session, coverage, candidates)
    return coverage


def stored_coverage(
    session: Session, requirements: Sequence[models.Requirement]
) -> tuple[RequirementCoverage, ...] | None:
    """None unless every requirement has its coverage."""
    ids = [requirement.id for requirement in requirements]
    rows = {
        row.requirement_id: row
        for row in session.scalars(
            select(models.Coverage).where(models.Coverage.requirement_id.in_(ids))
        )
    }
    if len(rows) != len(ids):
        return None
    facts: dict[UUID, list[UUID]] = {}
    for link in session.scalars(
        select(models.CoverageFact)
        .where(models.CoverageFact.requirement_id.in_(ids))
        .order_by(models.CoverageFact.score.desc(), models.CoverageFact.fact_id)
    ):
        facts.setdefault(link.requirement_id, []).append(link.fact_id)
    return tuple(
        RequirementCoverage(
            requirement_id=id_,
            status=rows[id_].status,
            rationale=rows[id_].rationale,
            fact_ids=tuple(facts.get(id_, ())),
        )
        for id_ in ids
    )


def _load_contact(session: Session) -> Contact:
    row = session.scalars(select(models.Profile)).one_or_none()
    if row is None:
        raise GenerationError("there are no contact details. Import a profile with ingest-facts")
    return Contact.model_validate(row)


def _load_verified_facts(session: Session) -> tuple[tuple[Fact, ...], Sequence[models.Fact]]:
    rows = session.scalars(
        select(models.Fact)
        .where(models.Fact.verified_at.is_not(None))
        .options(selectinload(models.Fact.technologies), selectinload(models.Fact.variants))
        .order_by(models.Fact.id)
    ).all()
    facts = tuple(Fact.model_validate(row) for row in rows)
    if not facts:
        raise GenerationError("there are no verified facts. Import a profile with ingest-facts")
    return facts, rows


def load_facts(
    session: Session, language: Language
) -> tuple[tuple[Fact, ...], tuple[FactVariant, ...]]:
    facts, rows = _load_verified_facts(session)
    variants = tuple(
        FactVariant.model_validate(variant)
        for row in rows
        for variant in row.variants
        if variant.approved_at is not None and variant.language is language
    )
    if not variants:
        raise GenerationError(
            f"there are no approved variants in '{language}'. Approve them with approve-variant"
        )
    return facts, variants


def load_role_text(
    session: Session, section: Section, role: Role, language: Language
) -> tuple[RoleText | None, str | None]:
    """The approved headline or summary, or the reason why there is none.

    A CV is still useful without them, and the one of another role never takes their place.
    """
    row = session.scalars(
        select(models.RoleText).where(
            models.RoleText.section == section,
            models.RoleText.role == role,
            models.RoleText.language == language,
        )
    ).one_or_none()
    if row is None:
        return None, f"there is none for '{role}' in '{language}'. Add it to your profile file"
    if row.approved_at is None:
        return None, f"it needs your approval: copilot approve-{section} {row.id}"
    return RoleText.model_validate(row), None


def _find_candidates(
    session: Session, embedder: Embedder, requirements: Sequence[models.Requirement]
) -> Candidates:
    found = retrieve_facts(session, embedder, requirements, limit=CANDIDATES_PER_REQUIREMENT)
    return {
        requirement_id: {result.fact.id: result.score for result in results}
        for requirement_id, results in found.items()
    }


def _store_cv(
    session: Session,
    posting: models.Posting,
    result: TailoringResult,
    *,
    language: Language,
    template: Template,
    markdown: str,
    now: datetime,
) -> models.CVVersion:
    base_cv = session.scalars(
        select(models.BaseCV).where(models.BaseCV.language == language, models.BaseCV.is_active)
    ).one_or_none()
    cv_id = uuid4()
    row = models.CVVersion(
        id=cv_id,
        posting_id=posting.id,
        base_cv_id=base_cv.id if base_cv else None,
        template=template.value,
        language=language,
        markdown=markdown,
        # Relative to the output folder, which can move. In the demo environment it is an S3 key.
        pdf_key=f"{cv_id}.pdf",
        status=CVStatus.DRAFT,
        # The clock that also dates the approvals: `check_cv` compares both.
        created_at=now,
    )
    session.add(row)
    session.flush()

    position = 0
    for line in result.lines:
        accepted = line.accepted
        position += accepted
        session.add(
            models.CVLine(
                cv_version_id=cv_id,
                section=line.plan.section.value,
                position=position if accepted else None,
                text=line.text,
                fact_ids=list(line.plan.fact_ids),
                variant_ids=list(line.plan.variant_ids),
                status=LineStatus.ACCEPTED if accepted else LineStatus.DROPPED,
                attempts=line.attempts,
                rejection=None if accepted else _last_rejection(line),
            )
        )
    session.flush()
    return row


def _store_coverage(
    session: Session, coverage: Sequence[RequirementCoverage], candidates: Candidates
) -> None:
    """Replace the coverage of the posting: the facts may have changed since the last time."""
    ids = [item.requirement_id for item in coverage]
    session.execute(delete(models.Coverage).where(models.Coverage.requirement_id.in_(ids)))
    for item in coverage:
        session.add(
            models.Coverage(
                requirement_id=item.requirement_id, status=item.status, rationale=item.rationale
            )
        )
    session.flush()
    session.add_all(
        models.CoverageFact(
            requirement_id=item.requirement_id,
            fact_id=fact_id,
            score=candidates[item.requirement_id][fact_id],
        )
        for item in coverage
        for fact_id in item.fact_ids
    )
    session.flush()


def _last_rejection(line: LineProgress) -> Rejection:
    """Everything that was wrong with the last draft, as the single rejection that a row stores."""
    rejections = line.failures[-1].rejections
    if len(rejections) == 1:
        return rejections[0]
    return Rejection(
        rule=rejections[0].rule,
        reason="; ".join(f"{rejection.rule}: {rejection.reason}" for rejection in rejections),
    )


def describe_cv(cv: GeneratedCV) -> Iterator[str]:
    """What the maintainer reads after generating: coverage, changes and what was left out."""
    names = {fact.id: _name(fact) for fact in cv.facts}
    coverage = {item.requirement_id: item for item in cv.result.coverage}
    counts = [
        f"{sum(item.status is status for item in coverage.values())} {label}"
        for status, label in (
            (CoverageStatus.COVERED, "covered"),
            (CoverageStatus.PARTIAL, "partial"),
            (CoverageStatus.GAP, "gap"),
        )
    ]
    yield f"COVERAGE ({', '.join(counts)})"
    for requirement in cv.requirements:
        item = coverage[requirement.id]
        yield f"  [{item.status}] {requirement.text} ({requirement.kind})"
        yield f"      {item.rationale}"
        for fact_id in item.fact_ids:
            yield f"      - {names[fact_id]}"

    yield ""
    yield f"ROLE {cv.role} (choose another with --role)"
    dropped = {line.plan.section for line in cv.result.dropped}
    for section, unavailable, shown in (
        (Section.HEADLINE, cv.unavailable_headline, "The CV shows the headline that you approved"),
        (
            Section.SUMMARY,
            cv.unavailable_summary,
            "The CV opens with the summary that you approved",
        ),
    ):
        if unavailable:
            yield f"  The CV has no {section}: {unavailable}"
        elif section in dropped:
            yield f"  The CV has no {section}: the approved one was dropped, as shown below"
        else:
            yield f"  {shown}"
    if cv.uncategorized_skills:
        yield f"  Skills without a group, printed under Other: {', '.join(cv.uncategorized_skills)}"
        yield '    Give each one a group in [[technologies]], with "category", and import again'

    rewritten = [line for line in cv.result.accepted if line.text != line.plan.source]
    if rewritten:
        yield ""
        yield f"REWRITTEN, compared with the text you approved ({len(rewritten)})"
        for line in rewritten:
            yield f"  - {line.plan.source}"
            yield f"  + {line.text}"
            if refused := line.why_not_approved:
                reasons = "; ".join(f"{item.rule}: {item.reason}" for item in refused)
                yield f"      your text did not pass: {reasons}"
            else:
                yield "      your text would have made the CV a page longer"
    if cv.result.dropped:
        yield ""
        yield from _describe_dropped(cv.result.dropped)
    if cv.result.without_variant:
        yield ""
        yield (
            f"NOT USED, without an approved variant in '{cv.row.language}'"
            f" ({len(cv.result.without_variant)})"
        )
        for fact in cv.result.without_variant:
            yield f"  - {names[fact.id]}"
    if cv.result.left_out:
        yield ""
        yield f"LEFT OUT, because other lines add more ({len(cv.result.left_out)})"
        for fact in cv.result.left_out:
            yield f"  - {names[fact.id]}"

    yield ""
    yield f"CV {cv.row.id} (draft, {len(cv.result.accepted)} lines)"
    yield f"  PDF: {cv.pdf_path}"
    yield f"  Markdown: {cv.markdown_path}"
    yield f"  Next: copilot approve {cv.row.id}"


def _describe_dropped(lines: Sequence[LineProgress]) -> Iterator[str]:
    yield f"DROPPED, because every draft failed the checks ({len(lines)})"
    for line in lines:
        rejection = _last_rejection(line)
        yield f"  - {line.text}"
        yield f"      {rejection.rule}: {rejection.reason}"


def _name(fact: Fact) -> str:
    return f"{fact.summary} ({fact.organization or fact.title or fact.kind})"
