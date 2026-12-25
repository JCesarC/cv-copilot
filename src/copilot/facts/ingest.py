"""Import of a profile file: compare it with the fact base, then write what the maintainer confirms.

The two steps are separate so that the maintainer sees exactly what will be written.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from copilot.db import models
from copilot.domain import (
    DomainModel,
    FactInput,
    FactSource,
    FactVariantInput,
    RoleTextInput,
    Technology,
    WrittenSection,
)
from copilot.facts.profile_file import (
    BaseCVDocument,
    FactEntry,
    ProfileEntry,
    ProfileFile,
    ProfileFileError,
    RoleTextEntry,
    fact_id,
)
from copilot.facts.technologies import TechnologyCatalog

type Changes = Mapping[str, tuple[Any, Any]]
"""Old and new value of each field that differs."""


@dataclass(frozen=True)
class ProfilePlan:
    entry: ProfileEntry
    row: models.Profile | None
    changes: Changes

    @property
    def is_pending(self) -> bool:
        return self.row is None or bool(self.changes)


@dataclass(frozen=True)
class BaseCVPlan:
    document: BaseCVDocument
    row: models.BaseCV | None
    """The same document from an earlier import."""
    active: models.BaseCV | None

    @property
    def is_pending(self) -> bool:
        return self.row is None or self.row is not self.active


@dataclass(frozen=True)
class VariantPlan:
    id: UUID
    variant: FactVariantInput
    row: models.FactVariant | None
    changes: Changes

    @property
    def is_pending(self) -> bool:
        return self.row is None or bool(self.changes)


@dataclass(frozen=True)
class FactPlan:
    entry: FactEntry
    fact: FactInput
    row: models.Fact | None
    changes: Changes
    variants: tuple[VariantPlan, ...]

    @property
    def is_confirmation_pending(self) -> bool:
        # A highlight says nothing about the fact, so it is not verified again for it.
        return (
            self.row is None
            or bool(self.changes.keys() - {"highlight"})
            or self.row.verified_at is None
        )

    @property
    def is_pending(self) -> bool:
        return (
            self.is_confirmation_pending
            or "highlight" in self.changes
            or any(variant.is_pending for variant in self.variants)
            or bool(self.withdrawn_approvals)
        )

    @property
    def ends_approvals(self) -> bool:
        """Whether the fact says something else than when the texts about it were approved.

        Evidence and the highlight are the exceptions: they say nothing new about the fact.
        """
        return bool(self.changes.keys() - {"evidence", "highlight"})

    @property
    def withdrawn_approvals(self) -> list[models.FactVariant]:
        """Approved variants that the maintainer has to look at again.

        An approval is about one text for one fact, so it ends when either changes. It also ends
        when the variant is no longer in the file. The row stays, because CV lines may cite it.
        """
        if self.row is None:
            return []
        kept = {plan.id for plan in self.variants if not plan.changes}
        return [
            variant
            for variant in self.row.variants
            if variant.approved_at is not None and (self.ends_approvals or variant.id not in kept)
        ]


@dataclass(frozen=True)
class RoleTextPlan:
    id: UUID
    entry: RoleTextEntry
    role_text: RoleTextInput
    row: models.RoleText | None
    changes: Changes

    @property
    def is_pending(self) -> bool:
        return self.row is None or bool(self.changes)


@dataclass(frozen=True)
class ImportPlan:
    profile: ProfilePlan | None
    base_cvs: tuple[BaseCVPlan, ...]
    facts: tuple[FactPlan, ...]
    technologies: TechnologyCatalog
    role_texts: tuple[RoleTextPlan, ...]
    """Headlines and summaries."""
    withdrawn_texts: tuple[models.RoleText, ...]
    """Approved headlines and summaries that the maintainer has to look at again.

    They can be missing from the file: editing a fact is enough to end the approval of the ones that
    rest on it.
    """

    @property
    def is_empty(self) -> bool:
        return not (
            (self.profile is not None and self.profile.is_pending)
            or any(cv.is_pending for cv in self.base_cvs)
            or any(fact.is_pending for fact in self.facts)
            or any(text.is_pending for text in self.role_texts)
            or self.technologies.changes()
        )


def plan_import(
    session: Session, file: ProfileFile, base_cvs: Sequence[BaseCVDocument] = ()
) -> ImportPlan:
    """Compare the file with the fact base. Nothing is written."""
    stored_technologies = session.scalars(
        select(models.Technology).order_by(models.Technology.name)
    )
    catalog = TechnologyCatalog(
        [Technology.model_validate(row) for row in stored_technologies], file.technologies
    )
    stored_facts = {
        row.id: row
        for row in session.scalars(
            select(models.Fact).options(
                selectinload(models.Fact.technologies), selectinload(models.Fact.variants)
            )
        )
    }
    facts = tuple(_plan_fact(entry, stored_facts.get(entry.id), catalog) for entry in file.facts)
    _reject_duplicates(facts, stored_facts)
    _reject_unknown_facts(file, stored_facts)
    stored_texts = {
        row.id: row
        for row in session.scalars(
            select(models.RoleText)
            .options(selectinload(models.RoleText.facts))
            .order_by(models.RoleText.language, models.RoleText.role, models.RoleText.section)
        )
    }
    role_texts = tuple(
        _plan_role_text(section, entry, stored_texts.get(entry.id(section)))
        for section, entry in file.role_texts
    )
    return ImportPlan(
        profile=_plan_profile(session, file.profile),
        base_cvs=tuple(_plan_base_cv(session, document) for document in base_cvs),
        facts=facts,
        technologies=catalog,
        role_texts=role_texts,
        withdrawn_texts=_withdrawn_texts(stored_texts.values(), role_texts, facts),
    )


def _plan_profile(session: Session, entry: ProfileEntry | None) -> ProfilePlan | None:
    if entry is None:
        return None
    row = session.scalars(select(models.Profile)).one_or_none()
    return ProfilePlan(entry, row, _changes(row, entry))


def _plan_base_cv(session: Session, document: BaseCVDocument) -> BaseCVPlan:
    rows = session.scalars(
        select(models.BaseCV).where(models.BaseCV.language == document.language)
    ).all()
    return BaseCVPlan(
        document=document,
        row=next((row for row in rows if row.source_sha256 == document.sha256), None),
        active=next((row for row in rows if row.is_active), None),
    )


def _plan_fact(entry: FactEntry, row: models.Fact | None, catalog: TechnologyCatalog) -> FactPlan:
    # By name, so that an alias and its technology in the same list count once.
    technologies = {t.name: t for t in map(catalog.resolve, entry.technologies)}
    fact = entry.to_fact(technologies.values())
    changes = dict(_changes(row, fact))
    if row is not None:
        # A technology is the same one when only its aliases or its spelling changed.
        old = {catalog.resolve(technology.name).name for technology in row.technologies}
        if old == technologies.keys():
            changes.pop("technologies", None)
    stored_variants = {variant.id: variant for variant in row.variants} if row else {}
    variants = []
    for variant in entry.variants:
        variant_id = entry.variant_id(variant)
        stored = stored_variants.get(variant_id)
        variants.append(VariantPlan(variant_id, variant, stored, _changes(stored, variant)))
    return FactPlan(entry, fact, row, changes, tuple(variants))


def _plan_role_text(
    section: WrittenSection, entry: RoleTextEntry, row: models.RoleText | None
) -> RoleTextPlan:
    role_text = entry.to_role_text(section)
    return RoleTextPlan(entry.id(section), entry, role_text, row, _changes(row, role_text))


def _withdrawn_texts(
    stored: Iterable[models.RoleText], plans: Iterable[RoleTextPlan], facts: Iterable[FactPlan]
) -> tuple[models.RoleText, ...]:
    edited = {plan.id for plan in plans if plan.changes}
    edited_facts = {plan.entry.id for plan in facts if plan.ends_approvals}
    return tuple(
        row
        for row in stored
        if row.approved_at is not None
        and (row.id in edited or not edited_facts.isdisjoint(row.fact_ids))
    )


def _changes(row: models.Base | None, new: DomainModel) -> Changes:
    if row is None:
        return {}
    old = type(new).model_validate(row)
    return {
        name: (getattr(old, name), getattr(new, name))
        for name in type(new).model_fields
        if getattr(old, name) != getattr(new, name)
    }


def _reject_duplicates(facts: Iterable[FactPlan], stored: Mapping[UUID, models.Fact]) -> None:
    """Refuse to store the same fact under two IDs, which happens when its key is renamed."""

    def content(fact: FactInput | models.Fact) -> tuple[object, ...]:
        texts = (fact.organization, fact.title, fact.summary)
        return (fact.kind, fact.start_date, fact.end_date, *((t or "").lower() for t in texts))

    planned = {plan.entry.id: plan for plan in facts}
    seen = {
        content(row): f"the stored fact {id}. If you renamed its key, restore the old one"
        for id, row in stored.items()
        if id not in planned
    }
    for plan in planned.values():
        if other := seen.get(content(plan.fact)):
            raise ProfileFileError(f"fact {plan.entry.key} repeats {other}")
        seen[content(plan.fact)] = f"fact {plan.entry.key}"


def _reject_unknown_facts(file: ProfileFile, stored: Iterable[UUID]) -> None:
    known = {*stored, *(entry.id for entry in file.facts)}
    problems = [
        f"{section} {entry.role}/{entry.language}: there is no fact with the key {key}"
        for section, entry in file.role_texts
        for key in entry.facts
        if fact_id(key) not in known
    ]
    if problems:
        raise ProfileFileError("\n".join(problems))


def apply_import(session: Session, plan: ImportPlan, *, now: datetime) -> None:
    """Write a plan that the maintainer has confirmed. The caller commits."""
    if plan.profile is not None and plan.profile.is_pending:
        profile = plan.profile.row or models.Profile()
        _copy(plan.profile.entry, profile)
        session.add(profile)
    for cv in plan.base_cvs:
        if cv.is_pending:
            _activate(session, cv)

    technologies = _write_technologies(session, plan.technologies)
    for fact_plan in plan.facts:
        _write_fact(session, fact_plan, technologies, now)
    session.flush()
    for row in plan.withdrawn_texts:
        row.approved_at = None
    for text_plan in plan.role_texts:
        if text_plan.is_pending:
            _write_role_text(session, text_plan)
    session.flush()


def _activate(session: Session, cv: BaseCVPlan) -> None:
    if cv.active is not None:
        cv.active.is_active = False
        # The database allows one active CV per language, so the old one has to go first.
        session.flush()
    if cv.row is not None:
        cv.row.is_active = True
    else:
        session.add(
            models.BaseCV(
                language=cv.document.language,
                markdown=cv.document.markdown,
                source_sha256=cv.document.sha256,
                is_active=True,
            )
        )


def _write_technologies(
    session: Session, catalog: TechnologyCatalog
) -> dict[str, models.Technology]:
    rows = {row.name.lower(): row for row in session.scalars(select(models.Technology))}
    for technology in catalog.changes():
        row = rows.setdefault(technology.name.lower(), models.Technology())
        row.name = technology.name
        row.aliases = list(technology.aliases)
        row.category = technology.category
        session.add(row)
    session.flush()
    for name, canonical in catalog.absorbed.items():
        absorbed, target = rows.pop(name), rows[canonical.lower()]
        for fact in session.scalars(
            select(models.Fact).where(models.Fact.technologies.contains(absorbed))
        ):
            others = [row for row in fact.technologies if row not in (absorbed, target)]
            fact.technologies = [*others, target]
        session.flush()
        session.delete(absorbed)
    session.flush()
    return rows


def _write_fact(
    session: Session,
    plan: FactPlan,
    technologies: Mapping[str, models.Technology],
    now: datetime,
) -> None:
    for variant in plan.withdrawn_approvals:
        variant.approved_at = None

    fact = plan.row
    if fact is None:
        fact = models.Fact(id=plan.entry.id, source=FactSource.IMPORT)
        session.add(fact)
    if plan.is_confirmation_pending:
        _copy(plan.fact, fact, exclude={"technologies"})
        fact.technologies = [technologies[t.name.lower()] for t in plan.fact.technologies]
        fact.embedding = None  # It described the old text.
        fact.verified_at = now
    else:
        fact.highlight = plan.fact.highlight

    for variant_plan in plan.variants:
        if variant_plan.is_pending:
            variant = variant_plan.row or models.FactVariant(id=variant_plan.id)
            _copy(variant_plan.variant, variant)
            variant.embedding = None
            variant.approved_at = None
            if variant_plan.row is None:
                fact.variants.append(variant)


def _write_role_text(session: Session, plan: RoleTextPlan) -> None:
    row = plan.row or models.RoleText(id=plan.id)
    _copy(plan.role_text, row, exclude={"fact_ids"})
    row.facts = [session.get_one(models.Fact, id_) for id_ in plan.role_text.fact_ids]
    session.add(row)


def _copy(source: DomainModel, row: models.Base, *, exclude: Iterable[str] = ()) -> None:
    for name in type(source).model_fields.keys() - set(exclude):
        setattr(row, name, getattr(source, name))


def pending_variants(session: Session, plan: ImportPlan) -> Sequence[models.FactVariant]:
    """Variants of the file that cannot be used until the maintainer approves them."""
    ids = [variant.id for fact in plan.facts for variant in fact.variants]
    rows = {
        row.id: row
        for row in session.scalars(
            select(models.FactVariant).where(
                models.FactVariant.id.in_(ids), models.FactVariant.approved_at.is_(None)
            )
        )
    }
    return [rows[id] for id in ids if id in rows]


def pending_role_texts(session: Session, plan: ImportPlan) -> Sequence[models.RoleText]:
    """Every headline and summary that waits for approval, also the ones that an edited fact sent
    back."""
    ids = {text.id for text in plan.role_texts}
    ids |= {row.id for row in plan.withdrawn_texts}
    return session.scalars(
        select(models.RoleText)
        .where(models.RoleText.id.in_(ids), models.RoleText.approved_at.is_(None))
        .order_by(models.RoleText.language, models.RoleText.role, models.RoleText.section)
    ).all()
