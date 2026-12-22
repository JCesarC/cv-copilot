"""Arrange accepted lines into a CV, before choosing an output format.

A line carries only its text. Everything printed around it (job title, organization and dates) is
read from the facts that the line cites, so no model writes a heading and none can be invented.
The document has no contact details: they are a separate argument of the renderers.
"""

from collections.abc import Iterable, Sequence
from datetime import date
from typing import NamedTuple
from uuid import UUID

from copilot.domain import (
    WORK_KINDS,
    DomainModel,
    DraftLine,
    Fact,
    FactKind,
    FactVariant,
    Language,
    Section,
)
from copilot.render.periods import format_period

_HEADINGS = {
    Language.EN: {
        Section.SUMMARY: "Summary",
        Section.SKILLS: "Skills",
        Section.EXPERIENCE: "Experience",
        Section.EDUCATION: "Education",
        Section.CREDENTIALS: "Certifications and courses",
        Section.LANGUAGES: "Languages",
    },
    Language.ES: {
        Section.SUMMARY: "Resumen",
        Section.SKILLS: "Habilidades",
        Section.EXPERIENCE: "Experiencia",
        Section.EDUCATION: "Educación",
        Section.CREDENTIALS: "Certificaciones y cursos",
        Section.LANGUAGES: "Idiomas",
    },
}

# A summary or a skill can come from any fact. The other sections print the dates of their facts,
# which only make sense for these kinds.
_KINDS = {
    Section.EXPERIENCE: WORK_KINDS,
    Section.EDUCATION: frozenset({FactKind.EDUCATION}),
    Section.CREDENTIALS: frozenset({FactKind.CERTIFICATION, FactKind.COURSE}),
    Section.LANGUAGES: frozenset({FactKind.SPOKEN_LANGUAGE}),
}


class RenderError(Exception):
    """The CV cannot be rendered without printing something wrong or unreadable."""


class CVItem(DomainModel):
    text: str
    period: str | None = None


class CVJob(DomainModel):
    title: str | None
    organization: str | None
    period: str
    items: tuple[CVItem, ...]


class CVSection(DomainModel):
    """Experience has jobs, and every other section has items."""

    kind: Section
    heading: str
    jobs: tuple[CVJob, ...] = ()
    items: tuple[CVItem, ...] = ()


class CVDocument(DomainModel):
    language: Language
    sections: tuple[CVSection, ...]


_CitedLine = tuple[DraftLine, tuple[Fact, ...]]


def build_document(
    lines: Iterable[DraftLine],
    facts: Iterable[Fact],
    *,
    language: Language,
    variants: Iterable[FactVariant] = (),
) -> CVDocument:
    """Group the lines by section and by job. Pass accepted lines only, in the order to print them.

    `variants` are used for their localized job titles, and only if they are approved, written in
    the language of the CV and cited by a line together with their fact.
    """
    facts_by_id = {fact.id: fact for fact in facts}
    placed: dict[Section, list[_CitedLine]] = {}
    for line in lines:
        section = _section_of(line)
        placed.setdefault(section, []).append((line, _cited_facts(line, section, facts_by_id)))

    titled = {
        variant.id: variant
        for variant in variants
        if variant.title and variant.approved_at and variant.language is language
    }
    return CVDocument(
        language=language,
        sections=tuple(
            CVSection(
                kind=section,
                heading=_HEADINGS[language][section],
                jobs=_jobs(placed[section], titled, language),
            )
            if section is Section.EXPERIENCE
            else CVSection(
                kind=section,
                heading=_HEADINGS[language][section],
                items=tuple(
                    _item(line, cited, section, language) for line, cited in placed[section]
                ),
            )
            for section in Section
            if section in placed
        ),
    )


def _section_of(line: DraftLine) -> Section:
    try:
        return Section(line.section)
    except ValueError as error:
        raise RenderError(f"unknown section {line.section!r}: {line.text}") from error


def _cited_facts(line: DraftLine, section: Section, facts: dict[UUID, Fact]) -> tuple[Fact, ...]:
    # The validator already checks rule 1. It is repeated because this is the last step before a
    # file exists, and headings are printed from these facts.
    if not line.fact_ids:
        raise RenderError(f"the line cites no fact: {line.text}")
    cited = []
    for fact_id in line.fact_ids:
        fact = facts.get(fact_id)
        if fact is None or fact.verified_at is None:
            raise RenderError(
                f"the line cites {fact_id}, which is not a verified fact: {line.text}"
            )
        if section in _KINDS and fact.kind not in _KINDS[section]:
            raise RenderError(f"a fact of kind {fact.kind} cannot be in {section}: {line.text}")
        cited.append(fact)
    return tuple(cited)


def _item(line: DraftLine, cited: Sequence[Fact], section: Section, language: Language) -> CVItem:
    if section not in _KINDS:
        return CVItem(text=_single_line(line.text))
    periods = {format_period(fact, language) for fact in cited}
    if len(periods) > 1:
        raise RenderError(f"the line cites facts with different dates: {line.text}")
    return CVItem(text=_single_line(line.text), period=periods.pop())


class _Job(NamedTuple):
    title: str | None
    organization: str | None
    period: str
    start: date
    end: date


def _jobs(
    lines: Sequence[_CitedLine], titled: dict[UUID, FactVariant], language: Language
) -> tuple[CVJob, ...]:
    """Group the lines by job, the current or latest one first."""

    def recorded(fact: Fact) -> _Job:
        return _Job(
            title=fact.title,
            organization=fact.organization,
            period=format_period(fact, language) or "",
            # Without the day, which is not printed: it must not split a job in two either.
            start=(fact.start_date or date.min).replace(day=1),
            end=(fact.end_date or date.max).replace(day=1),
        )

    # One line with a localized title names the whole job, so a variant without one does not split
    # the job in two. If approved titles differ, the first line decides.
    localized: dict[_Job, str] = {}
    for line, cited in lines:
        for variant in (titled[id_] for id_ in line.variant_ids if id_ in titled):
            for fact in cited:
                if variant.fact_id == fact.id and variant.title:
                    localized.setdefault(recorded(fact), variant.title)

    items: dict[_Job, list[CVItem]] = {}
    for line, cited in lines:
        jobs = {job._replace(title=localized.get(job, job.title)) for job in map(recorded, cited)}
        if len(jobs) > 1:
            raise RenderError(f"the line cites facts from different jobs: {line.text}")
        items.setdefault(jobs.pop(), []).append(CVItem(text=_single_line(line.text)))

    return tuple(
        CVJob(
            title=job.title,
            organization=job.organization,
            period=job.period,
            items=tuple(items[job]),
        )
        for job in sorted(items, key=lambda job: (job.end, job.start), reverse=True)
    )


def _single_line(text: str) -> str:
    return " ".join(text.split())
