"""Arrange accepted lines into a CV, before choosing an output format.

A line carries only its text. Everything printed around it (title, organization and dates) is
read from the facts that the line cites, so no model writes a heading and none can be invented.
The document has no contact details: they are a separate argument of the renderers.
"""

from collections.abc import Callable, Iterable, Sequence
from datetime import date
from typing import NamedTuple
from uuid import UUID

from copilot.domain import (
    SKILL_SEPARATOR,
    WORK_KINDS,
    DomainModel,
    DraftLine,
    Fact,
    FactKind,
    FactVariant,
    Language,
    Section,
    SkillCategory,
    Technology,
)
from copilot.render.periods import format_period
from copilot.skill_categories import category_lookup

_HEADINGS = {
    Language.EN: {
        Section.SUMMARY: "Summary",
        Section.SKILLS: "Skills",
        Section.EXPERIENCE: "Experience",
        Section.PROJECTS: "Projects",
        Section.EDUCATION: "Education",
        Section.CREDENTIALS: "Certifications and courses",
    },
    Language.ES: {
        Section.SUMMARY: "Resumen",
        Section.SKILLS: "Habilidades",
        Section.EXPERIENCE: "Experiencia",
        Section.PROJECTS: "Proyectos",
        Section.EDUCATION: "Educación",
        Section.CREDENTIALS: "Certificaciones y cursos",
    },
}

_SKILL_LABELS = {
    Language.EN: {
        SkillCategory.LANGUAGES: "Languages",
        SkillCategory.BACKEND: "Backend",
        SkillCategory.FRONTEND: "Frontend",
        SkillCategory.DATABASES: "Databases",
        SkillCategory.CLOUD_DEVOPS: "Cloud & DevOps",
        SkillCategory.AI: "AI",
        None: "Other",
    },
    Language.ES: {
        SkillCategory.LANGUAGES: "Lenguajes",
        SkillCategory.BACKEND: "Backend",
        SkillCategory.FRONTEND: "Frontend",
        SkillCategory.DATABASES: "Bases de datos",
        SkillCategory.CLOUD_DEVOPS: "Cloud y DevOps",
        SkillCategory.AI: "IA",
        None: "Otras",
    },
}

# A summary or a skill can come from any fact. The other sections print the dates of their facts,
# which only make sense for these kinds.
_KINDS = {
    Section.EXPERIENCE: WORK_KINDS,
    Section.PROJECTS: frozenset({FactKind.PROJECT}),
    Section.EDUCATION: frozenset({FactKind.EDUCATION}),
    Section.CREDENTIALS: frozenset({FactKind.CERTIFICATION, FactKind.COURSE}),
    Section.LANGUAGES: frozenset({FactKind.SPOKEN_LANGUAGE}),
}

# In these sections, the lines go in groups below a title and its dates.
_GROUPED = {Section.EXPERIENCE: "jobs", Section.PROJECTS: "projects"}


class RenderError(Exception):
    """The CV cannot be rendered without printing something wrong or unreadable."""


class CVItem(DomainModel):
    text: str
    period: str | None = None
    label: str | None = None
    """What the text is a list of, for a group of skills."""


class CVEntry(DomainModel):
    """A job or a project, with its lines."""

    title: str | None
    organization: str | None
    period: str
    items: tuple[CVItem, ...]


class CVSection(DomainModel):
    """Experience and projects have entries, and every other section has items."""

    kind: Section
    heading: str
    entries: tuple[CVEntry, ...] = ()
    items: tuple[CVItem, ...] = ()


class CVDocument(DomainModel):
    language: Language
    headline: str | None = None
    """What the person does, under the name."""
    spoken_languages: tuple[str, ...] = ()
    """They go in the header, in one line. A section would take four for the same."""
    sections: tuple[CVSection, ...]


_CitedLine = tuple[DraftLine, tuple[Fact, ...]]


def build_document(
    lines: Iterable[DraftLine],
    facts: Iterable[Fact],
    *,
    language: Language,
    variants: Iterable[FactVariant] = (),
    technologies: Iterable[Technology] = (),
) -> CVDocument:
    """Group the lines by section and by job or project.

    Pass accepted lines only, in the order to print them.

    `variants` are used for their localized titles, and only if they are approved, written in
    the language of the CV and cited by a line together with their fact.

    `technologies` carry the groups that the maintainer chose for the skills. The others go in the
    usual group of their name.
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
    headlines = [_single_line(line.text) for line, _ in placed.pop(Section.HEADLINE, [])]
    if len(headlines) > 1:
        raise RenderError(f"a CV has one headline, not {len(headlines)}: {' / '.join(headlines)}")
    category_of = category_lookup(technologies)

    def items(section: Section) -> tuple[CVItem, ...]:
        built = tuple(_item(line, cited, section, language) for line, cited in placed[section])
        if section is not Section.SKILLS:
            return built
        return _skill_groups(built, category_of, language)

    return CVDocument(
        language=language,
        headline=headlines[0] if headlines else None,
        spoken_languages=tuple(
            _single_line(line.text) for line, _ in placed.pop(Section.LANGUAGES, [])
        ),
        sections=tuple(
            CVSection(
                kind=section,
                heading=_HEADINGS[language][section],
                entries=_entries(placed[section], titled, section, language),
            )
            if section in _GROUPED
            else CVSection(
                kind=section,
                heading=_HEADINGS[language][section],
                items=items(section),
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


def _skill_groups(
    listed: tuple[CVItem, ...],
    category_of: Callable[[str], SkillCategory | None],
    language: Language,
) -> tuple[CVItem, ...]:
    """One item for each group, with the names in the order of the list.

    Grouping happens here, after every check: the line stays one list of names, and only how it is
    printed changes. A name without a group is printed too, at the end. When no name has one, the
    list is left as it is, because "Other" alone would say nothing.
    """
    names = [name for item in listed for name in _single_line(item.text).split(SKILL_SEPARATOR)]
    groups: dict[SkillCategory | None, list[str]] = {}
    for name in names:
        groups.setdefault(category_of(name), []).append(name)
    if set(groups) <= {None}:
        return listed
    return tuple(
        CVItem(text=SKILL_SEPARATOR.join(groups[group]), label=_SKILL_LABELS[language][group])
        for group in (*SkillCategory, None)
        if group in groups
    )


class _Heading(NamedTuple):
    """What tells one job or project from another."""

    title: str | None
    organization: str | None
    period: str
    start: date
    end: date


def _entries(
    lines: Sequence[_CitedLine],
    titled: dict[UUID, FactVariant],
    section: Section,
    language: Language,
) -> tuple[CVEntry, ...]:
    """Group the lines by job or project.

    The current or latest job goes first, because experience is read as a history. Projects keep
    the order of their lines, which puts the most relevant one first.
    """

    def recorded(fact: Fact) -> _Heading:
        return _Heading(
            title=fact.title,
            organization=fact.organization,
            period=format_period(fact, language) or "",
            # Without the day, which is not printed: it must not split an entry in two either.
            start=(fact.start_date or date.min).replace(day=1),
            end=(fact.end_date or date.max).replace(day=1),
        )

    # One line with a localized title names the whole entry, so a variant without one does not split
    # it in two. If approved titles differ, the first line decides.
    localized: dict[_Heading, str] = {}
    for line, cited in lines:
        for variant in (titled[id_] for id_ in line.variant_ids if id_ in titled):
            for fact in cited:
                if variant.fact_id == fact.id and variant.title:
                    localized.setdefault(recorded(fact), variant.title)

    items: dict[_Heading, list[CVItem]] = {}
    for line, cited in lines:
        found = {
            heading._replace(title=localized.get(heading, heading.title))
            for heading in map(recorded, cited)
        }
        if len(found) > 1:
            raise RenderError(
                f"the line cites facts from different {_GROUPED[section]}: {line.text}"
            )
        items.setdefault(found.pop(), []).append(CVItem(text=_single_line(line.text)))

    headings = list(items)
    if section is Section.EXPERIENCE:
        headings.sort(key=lambda heading: (heading.end, heading.start), reverse=True)
    return tuple(
        CVEntry(
            title=heading.title,
            organization=heading.organization,
            period=heading.period,
            items=tuple(items[heading]),
        )
        for heading in headings
    )


def _single_line(text: str) -> str:
    return " ".join(text.split())
