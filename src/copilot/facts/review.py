"""Plain text that the maintainer reads before confirming an import or approving a variant."""

from collections.abc import Iterable, Iterator, Sequence
from datetime import date
from typing import Any

from copilot.db import models
from copilot.domain import (
    PRACTICE_KINDS,
    DatePrecision,
    Evidence,
    FactInput,
    FactKind,
    FactVariantInput,
    Metric,
    MetricKind,
    ProfileLink,
    SummaryInput,
    Technology,
)
from copilot.facts.ingest import Changes, FactPlan, ImportPlan, SummaryPlan
from copilot.facts.profile_file import ProfileFile

_DATE_FORMATS = {
    DatePrecision.YEAR: "%Y",
    DatePrecision.MONTH: "%Y-%m",
    DatePrecision.DAY: "%Y-%m-%d",
}


def describe_import(plan: ImportPlan) -> Iterator[str]:
    if plan.profile is not None and plan.profile.is_pending:
        if plan.profile.row is None:
            yield "NEW profile"
            entry = plan.profile.entry
            yield from _fields(entry, type(entry).model_fields)
        else:
            yield "CHANGED profile"
            yield from _describe_changes(plan.profile.changes)
    for cv in plan.base_cvs:
        if cv.is_pending:
            replaced = " (replaces the active one)" if cv.active else ""
            yield f"NEW base CV [{cv.document.language}] {cv.document.path}{replaced}"
    for technology in plan.technologies.changes():
        status = "CHANGED" if plan.technologies.stored_version(technology) else "NEW"
        yield f"{status} technology {_text(technology)}"
    for name, canonical in plan.technologies.absorbed.items():
        yield f"CHANGED technology {name} becomes an alias of {canonical}"

    for fact in plan.facts:
        if fact.is_pending:
            yield ""
            yield from _describe_fact(fact)
    for summary in plan.summaries:
        if summary.is_pending:
            yield ""
            yield from _describe_summary_plan(summary)
    if plan.withdrawn_summaries:
        yield ""
    for row in plan.withdrawn_summaries:
        yield f"summary [{_summary_slot(row)}] loses its approval"

    unchanged = sum(not fact.is_pending for fact in plan.facts)
    if unchanged:
        yield ""
        yield f"{unchanged} facts already imported, without changes"


def _describe_fact(plan: FactPlan) -> Iterator[str]:
    fact = plan.fact
    status = "NEW" if plan.row is None else "CHANGED"
    yield f"{status} {fact.kind} [{fact.language}] {plan.entry.key}"
    yield from _headline(fact)
    if plan.row is None:
        yield from _fields(fact, ("context", "metrics", "technologies", "evidence"))
    else:
        yield from _describe_changes(plan.changes)
    for variant in plan.variants:
        if variant.row is None:
            title = f"{variant.variant.title}: " if variant.variant.title else ""
            yield f"  new variant [{_slot(variant.variant)}] {title}{variant.variant.text}"
        elif variant.changes:
            yield f"  changed variant [{_slot(variant.variant)}]"
            yield from (f"  {line}" for line in _describe_changes(variant.changes))
    for row in plan.withdrawn_approvals:
        yield f"  variant [{_slot(row)}] loses its approval"


def _describe_summary_plan(plan: SummaryPlan) -> Iterator[str]:
    yield f"{'NEW' if plan.row is None else 'CHANGED'} summary [{_summary_slot(plan.summary)}]"
    if plan.row is not None and "text" in plan.changes:
        yield f"  before: {plan.row.text}"
    yield f"  {plan.summary.text}"
    # By key, because the IDs that would show in a list of changes say nothing to the maintainer.
    yield f"  facts: {', '.join(plan.entry.facts)}"


def _headline(fact: FactInput) -> Iterator[str]:
    header = ", ".join(part for part in (fact.title, fact.organization) if part)
    yield "  " + " | ".join(part for part in (header, format_dates(fact)) if part)
    yield f"  {fact.summary}"


def describe_variant(variant: FactVariantInput, fact: FactInput) -> Iterator[str]:
    """A variant above the fact that it has to match."""
    yield f"VARIANT [{_slot(variant)}]"
    yield from _fields(variant, ("title",))
    yield f"  {variant.text}"
    yield ""
    yield f"FACT [{fact.language}]"
    yield from _headline(fact)
    yield from _fields(fact, ("context", "metrics", "technologies"))


def describe_summary(summary: SummaryInput, facts: Iterable[FactInput]) -> Iterator[str]:
    """A summary above every fact that it rests on."""
    yield f"SUMMARY [{_summary_slot(summary)}]"
    yield f"  {summary.text}"
    for fact in facts:
        yield ""
        yield f"FACT [{fact.language}]"
        yield from _headline(fact)
        yield from _fields(fact, ("context", "metrics", "technologies"))


def format_dates(fact: FactInput) -> str:
    """The dates of a fact, no more precise than they are known."""

    def text(value: date) -> str:
        assert fact.date_precision is not None  # FactInput guarantees it when there are dates.
        return value.strftime(_DATE_FORMATS[fact.date_precision])

    if fact.kind is FactKind.SPOKEN_LANGUAGE:
        return ""
    if fact.kind is FactKind.CERTIFICATION and fact.end_date:
        expires = f", expires {text(fact.expires_on)}" if fact.expires_on else ""
        return f"issued {text(fact.end_date)}{expires}"
    start = text(fact.start_date) if fact.start_date else None
    if fact.end_date:
        return f"{start} to {text(fact.end_date)}" if start else text(fact.end_date)
    if fact.kind in PRACTICE_KINDS:
        return f"{start} to present"
    return f"since {start}, in progress" if start else "in progress"


def describe_pending_variants(
    variants: Sequence[models.FactVariant], file: ProfileFile
) -> Iterator[str]:
    if not variants:
        return
    keys = {entry.id: entry.key for entry in file.facts}
    yield ""
    yield f"{len(variants)} variants need your approval (copilot approve-variant <id>):"
    for variant in variants:
        yield f"  {variant.id}  {keys[variant.fact_id]} [{_slot(variant)}]"


def describe_pending_summaries(summaries: Sequence[models.Summary]) -> Iterator[str]:
    if not summaries:
        return
    yield ""
    yield f"{len(summaries)} summaries need your approval (copilot approve-summary <id>):"
    for summary in summaries:
        yield f"  {summary.id}  [{_summary_slot(summary)}]"


def _summary_slot(summary: Any) -> str:
    return f"{summary.role}/{summary.language}"


def _slot(variant: Any) -> str:
    return f"{variant.language}/{variant.angle}"


def _fields(source: object, names: Iterable[str]) -> Iterator[str]:
    for name in names:
        if value := getattr(source, name):
            yield f"  {name}: {_text(value)}"


def _describe_changes(changes: Changes) -> Iterator[str]:
    for name, (old, new) in changes.items():
        yield f"  {name}: {_text(old)} -> {_text(new)}"


def _text(value: object) -> str:
    match value:
        case None | ():
            return "(none)"
        case tuple():
            return "; ".join(map(_text, value))
        case Metric(value=number, unit=unit, label=label):
            suffix = "%" if value.kind is MetricKind.PERCENTAGE else f" {unit}" if unit else ""
            return f"{number}{suffix} ({label})"
        case Evidence(reference=reference, note=note):
            return f"{reference}{f' ({note})' if note else ''}"
        case Technology(name=name, aliases=aliases):
            return f"{name}{f' (also {", ".join(aliases)})' if aliases else ''}"
        case ProfileLink(label=label, url=url):
            return f"{label} {url}"
        case _:
            return str(value)
