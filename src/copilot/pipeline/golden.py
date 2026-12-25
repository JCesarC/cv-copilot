"""Golden cases: the facts that the maintainer wants in the CV for a posting (docs/spec.md, 9).

A case keeps the coverage that the model gave, so scoring the selection calls no model and the
limits and points of `selection` can be tried as many times as needed.
"""

import json
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid5

from pydantic import ValidationError
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.domain import (
    PRACTICE_KINDS,
    CoverageStatus,
    DomainModel,
    Fact,
    FactVariant,
    Language,
    NonEmptyStr,
    PostingRequirement,
    Requirement,
    RequirementCoverage,
    Role,
    RoleText,
    Section,
)
from copilot.facts.profile_file import fact_id
from copilot.pipeline.generation import (
    GenerationError,
    load_facts,
    load_role_text,
    stored_coverage,
)
from copilot.pipeline.postings import requirements_in_order
from copilot.pipeline.roles import role_from_title
from copilot.pipeline.selection import select_lines

_SCORED = (Section.EXPERIENCE, Section.PROJECTS)
"""The sections where the selection has a choice. Education and languages always appear."""


class GoldenError(Exception):
    """The case cannot be written or scored. The message says why."""


class GoldenRequirement(Requirement):
    status: CoverageStatus
    facts: tuple[NonEmptyStr, ...] = ()
    """Keys of the facts that the coverage step named."""


class GoldenCase(DomainModel):
    posting: NonEmptyStr
    title: NonEmptyStr | None = None
    role: Role | None = None
    """Without it, the one that the title names."""
    language: Language = Language.EN
    expected: tuple[NonEmptyStr, ...]
    """Keys of the work and project facts that the CV should have."""
    requirements: tuple[GoldenRequirement, ...]


@dataclass(frozen=True)
class CaseScore:
    right: tuple[UUID, ...]
    extra: tuple[UUID, ...]
    """Chosen, and the maintainer would not have."""
    missed: tuple[UUID, ...]

    @property
    def precision(self) -> float:
        chosen = len(self.right) + len(self.extra)
        return len(self.right) / chosen if chosen else 1.0

    @property
    def recall(self) -> float:
        expected = len(self.right) + len(self.missed)
        return len(self.right) / expected if expected else 1.0


def load_case(path: Path) -> GoldenCase:
    try:
        return GoldenCase.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, ValidationError) as error:
        raise GoldenError(f"cannot read {path}: {error}") from error


def reference_id(reference: str) -> UUID:
    """A fact of the profile file is named by its key, and any other one by its ID."""
    try:
        return UUID(reference)
    except ValueError:
        return fact_id(reference)


def chosen_facts(
    requirements: Sequence[PostingRequirement],
    coverage: Sequence[RequirementCoverage],
    *,
    facts: Iterable[Fact],
    variants: Iterable[FactVariant],
    language: Language,
    role: Role,
    summary: RoleText | None,
) -> tuple[UUID, ...]:
    selection = select_lines(
        facts=facts,
        variants=variants,
        requirements=requirements,
        coverage=coverage,
        language=language,
        role=role,
        summary=summary,
    )
    return tuple(line.fact_ids[0] for line in selection.lines if line.section in _SCORED)


def score_case(
    case: GoldenCase,
    *,
    facts: Sequence[Fact],
    variants: Iterable[FactVariant],
    summary: RoleText | None,
) -> CaseScore:
    known = {fact.id for fact in facts}
    named = [*case.expected, *(key for item in case.requirements for key in item.facts)]
    if unknown := sorted({key for key in named if reference_id(key) not in known}):
        raise GoldenError(f"the profile has no verified fact {', '.join(unknown)}")

    requirements, coverage = [], []
    for number, item in enumerate(case.requirements):
        id_ = uuid5(fact_id("golden"), str(number))
        requirements.append(
            PostingRequirement(
                id=id_, kind=item.kind, text=item.text, technologies=item.technologies
            )
        )
        coverage.append(
            RequirementCoverage(
                requirement_id=id_,
                status=item.status,
                rationale="golden case",
                fact_ids=tuple(reference_id(key) for key in item.facts),
            )
        )
    chosen = chosen_facts(
        requirements,
        coverage,
        facts=facts,
        variants=variants,
        language=case.language,
        role=case.role or role_from_title(case.title),
        summary=summary,
    )
    expected = dict.fromkeys(reference_id(key) for key in case.expected)
    return CaseScore(
        right=tuple(id_ for id_ in chosen if id_ in expected),
        extra=tuple(id_ for id_ in chosen if id_ not in expected),
        missed=tuple(id_ for id_ in expected if id_ not in chosen),
    )


def export_case(session: Session, posting: models.Posting, keys: Mapping[UUID, str]) -> str:
    """The case of a posting that already has a CV, as the text of its file.

    `expected` starts with what the selection chose, so the maintainer only corrects it.
    `keys` are the names of the facts in the profile file.
    """
    rows = requirements_in_order(posting)
    coverage = stored_coverage(session, rows) if rows else None
    if coverage is None:
        raise GenerationError("the posting has no coverage yet. Run generate on it first")
    facts, variants = load_facts(session, Language.EN)
    role = role_from_title(posting.title)
    summary, _ = load_role_text(session, Section.SUMMARY, role, Language.EN)
    requirements = tuple(PostingRequirement.model_validate(row) for row in rows)
    chosen = chosen_facts(
        requirements,
        coverage,
        facts=facts,
        variants=variants,
        language=Language.EN,
        role=role,
        summary=summary,
    )
    return case_text(posting.raw_text, posting.title, requirements, coverage, facts, chosen, keys)


def case_text(
    posting: str,
    title: str | None,
    requirements: Sequence[PostingRequirement],
    coverage: Sequence[RequirementCoverage],
    facts: Sequence[Fact],
    chosen: Sequence[UUID],
    keys: Mapping[UUID, str],
) -> str:
    def key(id_: UUID) -> str:
        return keys.get(id_, str(id_))

    def quoted(value: str) -> str:
        return json.dumps(value, ensure_ascii=False)

    def listed(values: Iterable[str]) -> str:
        return f"[{', '.join(map(quoted, values))}]"

    def choice(fact: Fact) -> str:
        where = fact.organization or fact.title
        off = "" if fact.id in chosen else "# "
        return f"    {off}{quoted(key(fact.id))},  # {fact.summary} ({where})"

    work = [fact for fact in facts if fact.kind in PRACTICE_KINDS]
    escaped = posting.replace("\\", "\\\\").replace('"""', '""\\"')
    lines = [
        "# `expected` has the facts that you want in this CV. It starts with what the copilot",
        "# chose: remove the # of a line to add it, or put a # in front to drop it.",
        "expected = [",
        *(choice(fact) for fact in sorted(work, key=lambda f: (f.id not in chosen, key(f.id)))),
        "]",
        "",
        *([f"title = {quoted(title)}"] if title else []),
        f'posting = """\n{escaped}\n"""',
    ]
    answers = {item.requirement_id: item for item in coverage}
    for requirement in requirements:
        item = answers[requirement.id]
        lines += [
            "",
            "[[requirements]]",
            f"kind = {quoted(requirement.kind.value)}",
            f"text = {quoted(requirement.text)}",
            f"technologies = {listed(requirement.technologies)}",
            f"status = {quoted(item.status.value)}",
            f"facts = {listed(map(key, item.fact_ids))}",
        ]
    return "\n".join(lines) + "\n"
