"""The profile file: a hand-written TOML file with facts (docs/spec.md, section 8).

Reading it touches neither the database nor a model. `data/sample/profile.toml` shows every field.
"""

import re
import tomllib
from collections import Counter
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Any, NamedTuple, Self
from uuid import UUID, uuid5

from pydantic import BeforeValidator, Field, ValidationError, model_validator

from copilot.domain import (
    DatePrecision,
    DomainModel,
    Evidence,
    FactInput,
    FactKind,
    FactVariantInput,
    Language,
    Metric,
    NonEmptyStr,
    ProfileLink,
    Role,
    RoleTextInput,
    Section,
    Technology,
    WrittenSection,
)

FACT_NAMESPACE = UUID("d6c58989-050b-4241-b517-99ab7b9a505d")
"""Never change it: the ID of every imported fact, headline and summary is derived from it."""


class ProfileFileError(Exception):
    """The file cannot be imported. The message is meant for the person who wrote it."""


class PartialDate(NamedTuple):
    """A date as precise as it is known, with the unknown part set to 1."""

    value: date
    precision: DatePrecision


def _parse_partial_date(value: object) -> object:
    # TOML reads 2022 as a number, 2022-03-15 as a date and "2022-03" as a string.
    match = re.fullmatch(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", str(value))
    if match is None:
        raise ValueError('write the date as 2022, "2022-03" or 2022-03-15')
    year, month, day = match.groups()
    precision = DatePrecision.DAY if day else DatePrecision.MONTH if month else DatePrecision.YEAR
    return PartialDate(date(int(year), int(month or 1), int(day or 1)), precision)


def _single_line(value: object) -> object:
    return " ".join(value.split()) if isinstance(value, str) else value


FileDate = Annotated[PartialDate, BeforeValidator(_parse_partial_date)]
Prose = Annotated[NonEmptyStr, BeforeValidator(_single_line)]
"""Text that may be wrapped over several lines in the file."""
FactKey = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]


def fact_id(key: str) -> UUID:
    return uuid5(FACT_NAMESPACE, key)


class VariantEntry(FactVariantInput):
    text: Prose


class FactEntry(DomainModel):
    key: FactKey
    """Names the fact for good, so that a later import recognizes it after an edit."""
    kind: FactKind
    language: Language
    organization: NonEmptyStr | None = None
    title: NonEmptyStr | None = None
    start_date: FileDate | None = None
    end_date: FileDate | None = None
    expires_on: FileDate | None = None
    summary: Prose
    context: Prose | None = None
    metrics: tuple[Metric, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    technologies: tuple[NonEmptyStr, ...] = ()
    """Names or aliases. The import resolves them against the known technologies."""
    highlight: bool = False
    variants: tuple[VariantEntry, ...] = ()

    @property
    def id(self) -> UUID:
        return fact_id(self.key)

    def variant_id(self, variant: FactVariantInput) -> UUID:
        return uuid5(self.id, f"{variant.language}/{variant.angle}")

    def to_fact(self, technologies: Iterable[Technology]) -> FactInput:
        dates = {
            name: partial
            for name in ("start_date", "end_date", "expires_on")
            if (partial := getattr(self, name)) is not None
        }
        # One precision per fact, the least precise. Every date is cut down to it.
        order = list(DatePrecision)
        precision = min((d.precision for d in dates.values()), key=order.index, default=None)
        return FactInput(
            kind=self.kind,
            language=self.language,
            organization=self.organization,
            title=self.title,
            date_precision=precision,
            summary=self.summary,
            context=self.context,
            metrics=self.metrics,
            evidence=self.evidence,
            technologies=tuple(technologies),
            highlight=self.highlight,
            **{name: _truncate(d.value, precision) for name, d in dates.items()},
        )

    @model_validator(mode="after")
    def _one_variant_per_language_and_angle(self) -> Self:
        slots = Counter(f"{v.language}/{v.angle}" for v in self.variants)
        if repeated := [slot for slot, count in slots.items() if count > 1]:
            raise ValueError(f"more than one variant for {', '.join(repeated)}")
        return self


def _truncate(value: date, precision: DatePrecision | None) -> date:
    match precision:
        case DatePrecision.YEAR:
            return value.replace(month=1, day=1)
        case DatePrecision.MONTH:
            return value.replace(day=1)
        case _:
            return value


class RoleTextEntry(DomainModel):
    """A `[[headlines]]` or `[[summaries]]` entry."""

    role: Role
    language: Language
    text: Prose
    facts: Annotated[tuple[FactKey, ...], Field(min_length=1)]
    """Keys of the facts it rests on, from this file or from an earlier import."""

    def id(self, section: WrittenSection) -> UUID:
        # The key of a fact has no slash, so the ID of a text is never the ID of a fact.
        return uuid5(FACT_NAMESPACE, f"{section}/{self.role}/{self.language}")

    def to_role_text(self, section: WrittenSection) -> RoleTextInput:
        return RoleTextInput(
            section=section,
            role=self.role,
            language=self.language,
            text=self.text,
            fact_ids=tuple(sorted({fact_id(key) for key in self.facts})),
        )


class ProfileEntry(DomainModel):
    full_name: NonEmptyStr
    email: NonEmptyStr
    phone: NonEmptyStr | None = None
    location: NonEmptyStr | None = None
    links: tuple[ProfileLink, ...] = ()


class BaseCVEntry(DomainModel):
    language: Language
    path: Path
    """Markdown file, relative to the profile file."""


class BaseCVDocument(NamedTuple):
    language: Language
    path: Path
    markdown: str
    sha256: str


class ProfileFile(DomainModel):
    """Every section is optional, so a small file can add one course later."""

    profile: ProfileEntry | None = None
    base_cvs: tuple[BaseCVEntry, ...] = ()
    technologies: tuple[Technology, ...] = ()
    """Only the ones that need aliases. The rest are created from the names used in the facts."""
    facts: tuple[FactEntry, ...] = ()
    headlines: tuple[RoleTextEntry, ...] = ()
    summaries: tuple[RoleTextEntry, ...] = ()

    @property
    def role_texts(self) -> tuple[tuple[WrittenSection, RoleTextEntry], ...]:
        """The headlines and the summaries, each with the section where it is printed."""
        return (
            *((Section.HEADLINE, entry) for entry in self.headlines),
            *((Section.SUMMARY, entry) for entry in self.summaries),
        )

    @model_validator(mode="after")
    def _no_repeated_entries(self) -> Self:
        for what, values in (
            ("fact key", [fact.key for fact in self.facts]),
            ("technology", [technology.name.lower() for technology in self.technologies]),
            ("base CV language", [cv.language.value for cv in self.base_cvs]),
            ("headline", [f"{entry.role}/{entry.language}" for entry in self.headlines]),
            ("summary", [f"{entry.role}/{entry.language}" for entry in self.summaries]),
        ):
            if repeated := [value for value, count in Counter(values).items() if count > 1]:
                raise ValueError(f"repeated {what}: {', '.join(repeated)}")
        return self


def load_profile_file(path: Path) -> ProfileFile:
    try:
        # Decimal keeps 99.90 exact. A float would not.
        data = tomllib.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ProfileFileError(f"cannot read {path}: {error}") from error
    try:
        file = ProfileFile.model_validate(data)
    except ValidationError as error:
        raise ProfileFileError(_describe(error, data)) from error

    problems = []
    for entry in file.facts:
        try:
            entry.to_fact(())
        except ValidationError as error:
            problems += [f"fact {entry.key}: {_message(detail)}" for detail in error.errors()]
    if problems:
        raise ProfileFileError("\n".join(problems))
    return file


def read_base_cv(entry: BaseCVEntry, profile_path: Path) -> BaseCVDocument:
    path = profile_path.parent / entry.path
    try:
        content = path.read_bytes()
        markdown = content.decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ProfileFileError(f"cannot read the base CV {path} as Markdown: {error}") from error
    if not markdown.strip():
        raise ProfileFileError(f"the base CV {path} is empty")
    return BaseCVDocument(entry.language, path, markdown, sha256(content).hexdigest())


def _describe(error: ValidationError, data: dict[str, Any]) -> str:
    return "\n".join(
        f"{_locate(detail['loc'], data)}: {_message(detail)}" for detail in error.errors()
    )


def _locate(location: tuple[int | str, ...], data: dict[str, Any]) -> str:
    """Name a fact by its key, because nobody counts entries in a long file."""
    match location:
        case ("facts", int(index), *rest):
            entry = data["facts"][index]
            key = entry.get("key") if isinstance(entry, dict) else None
            name = f"fact {key}" if key else f"fact number {index + 1}"
            return ", ".join([name, ".".join(map(str, rest))] if rest else [name])
        case ():
            return "file"
        case _:
            return ".".join(map(str, location))


def _message(detail: Any) -> str:
    return str(detail["msg"]).removeprefix("Value error, ")
