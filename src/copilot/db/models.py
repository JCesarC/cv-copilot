"""SQLAlchemy models for the data model in docs/spec.md, section 5.

There are no indexes for full-text or vector search: at a few hundred facts an exact scan is fast
and never misses a row (docs/adr/0001-local-embeddings.md).
"""

from datetime import date, datetime
from uuid import UUID

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Column,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy import text as sql
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from copilot.db.types import PydanticJSONB, enum_column
from copilot.domain import (
    MAX_LINE_ATTEMPTS,
    Angle,
    ApplicationStatus,
    CoverageStatus,
    CVStatus,
    DatePrecision,
    Evidence,
    FactKind,
    FactSource,
    Language,
    LineStatus,
    Metric,
    PostingSource,
    ProfileLink,
    Rejection,
    RequirementKind,
    Role,
    Section,
    SkillCategory,
)

EMBEDDING_DIMENSIONS = 1024
"""Fixed by the model chosen in ADR 0001. Changing it takes a migration."""


class Base(DeclarativeBase):
    # Explicit names, so that later migrations can refer to every constraint.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012 (SQLAlchemy reads it as a plain attribute)
        str: Text,
        datetime: DateTime(timezone=True),
        list[str]: ARRAY(Text),
        list[UUID]: ARRAY(Uuid),
        list[float]: VECTOR(EMBEDDING_DIMENSIONS),
    }


def _uuid_primary_key() -> Mapped[UUID]:
    return mapped_column(primary_key=True, server_default=func.gen_random_uuid())


class Profile(Base):
    """Contact details for the CV header. Never sent to an external API."""

    __tablename__ = "profile"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, server_default=sql("1"))
    full_name: Mapped[str]
    email: Mapped[str]
    phone: Mapped[str | None]
    location: Mapped[str | None]
    links: Mapped[tuple[ProfileLink, ...]] = mapped_column(
        PydanticJSONB(tuple[ProfileLink, ...]), server_default=sql("'[]'::jsonb")
    )


class BaseCV(Base):
    __tablename__ = "base_cvs"
    __table_args__ = (
        UniqueConstraint("language", "source_sha256"),
        Index(
            "uq_base_cvs_active_language",
            "language",
            unique=True,
            postgresql_where=sql("is_active"),
        ),
        CheckConstraint("source_sha256 ~ '^[0-9a-f]{64}$'", name="source_sha256_format"),
    )

    id: Mapped[UUID] = _uuid_primary_key()
    language: Mapped[Language] = mapped_column(enum_column(Language, "language"))
    markdown: Mapped[str]
    source_sha256: Mapped[str]
    is_active: Mapped[bool]
    imported_at: Mapped[datetime] = mapped_column(server_default=func.now())


fact_technologies = Table(
    "fact_technologies",
    Base.metadata,
    Column("fact_id", ForeignKey("facts.id", ondelete="CASCADE"), primary_key=True),
    Column("technology_id", ForeignKey("technologies.id"), primary_key=True),
)


class Technology(Base):
    __tablename__ = "technologies"
    __table_args__ = (Index("uq_technologies_lower_name", sql("lower(name)"), unique=True),)

    id: Mapped[UUID] = _uuid_primary_key()
    name: Mapped[str]
    aliases: Mapped[list[str]] = mapped_column(server_default=sql("'{}'"))
    category: Mapped[SkillCategory | None] = mapped_column(enum_column(SkillCategory, "category"))


class Fact(Base):
    """A fact. The CHECK constraints repeat the rules of copilot.domain.FactInput."""

    __tablename__ = "facts"
    __table_args__ = (
        CheckConstraint(
            "(date_precision IS NULL) = (num_nonnulls(start_date, end_date, expires_on) = 0)",
            name="precision_with_dates",
        ),
        CheckConstraint(
            "date_precision = 'day' OR ("
            "extract(day FROM coalesce(start_date, '2000-01-01')) = 1"
            " AND extract(day FROM coalesce(end_date, '2000-01-01')) = 1"
            " AND extract(day FROM coalesce(expires_on, '2000-01-01')) = 1)",
            name="unknown_day_is_first",
        ),
        CheckConstraint(
            "date_precision <> 'year' OR ("
            "extract(month FROM coalesce(start_date, '2000-01-01')) = 1"
            " AND extract(month FROM coalesce(end_date, '2000-01-01')) = 1"
            " AND extract(month FROM coalesce(expires_on, '2000-01-01')) = 1)",
            name="unknown_month_is_january",
        ),
        CheckConstraint("end_date >= start_date", name="end_after_start"),
        CheckConstraint("expires_on >= end_date", name="expires_after_issue"),
        CheckConstraint(
            "kind NOT IN ('achievement', 'responsibility') OR start_date IS NOT NULL",
            name="work_has_start",
        ),
        CheckConstraint("kind <> 'project' OR start_date IS NOT NULL", name="project_has_start"),
        CheckConstraint(
            "kind IN ('achievement', 'responsibility') OR title IS NOT NULL",
            name="credential_has_title",
        ),
        CheckConstraint(
            "kind <> 'certification' OR end_date IS NOT NULL", name="certification_has_issue_date"
        ),
        CheckConstraint(
            "kind = 'certification' OR expires_on IS NULL", name="only_certifications_expire"
        ),
        CheckConstraint(
            "kind <> 'spoken_language'"
            " OR num_nonnulls(organization, start_date, end_date, expires_on) = 0",
            name="spoken_language_is_bare",
        ),
        CheckConstraint(
            "NOT highlight OR kind IN ('achievement', 'responsibility', 'project')",
            name="highlight_is_practice",
        ),
    )

    id: Mapped[UUID] = _uuid_primary_key()
    kind: Mapped[FactKind] = mapped_column(enum_column(FactKind, "kind"))
    language: Mapped[Language] = mapped_column(enum_column(Language, "language"))
    organization: Mapped[str | None]
    title: Mapped[str | None]
    start_date: Mapped[date | None]
    end_date: Mapped[date | None]
    expires_on: Mapped[date | None]
    date_precision: Mapped[DatePrecision | None] = mapped_column(
        enum_column(DatePrecision, "date_precision")
    )
    summary: Mapped[str]
    context: Mapped[str | None]
    metrics: Mapped[tuple[Metric, ...]] = mapped_column(
        PydanticJSONB(tuple[Metric, ...]), server_default=sql("'[]'::jsonb")
    )
    evidence: Mapped[tuple[Evidence, ...]] = mapped_column(
        PydanticJSONB(tuple[Evidence, ...]), server_default=sql("'[]'::jsonb")
    )
    highlight: Mapped[bool] = mapped_column(server_default=sql("false"), default=False)
    source: Mapped[FactSource] = mapped_column(enum_column(FactSource, "source"))
    verified_at: Mapped[datetime | None]
    # Generated by PostgreSQL, so it can never be out of date. It covers this table only: a
    # generated column cannot read the technologies of the fact.
    tsv: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector("
            "CASE language WHEN 'es' THEN 'spanish'::regconfig ELSE 'english'::regconfig END, "
            "coalesce(title, '') || ' ' || coalesce(organization, '') || ' ' || summary"
            " || ' ' || coalesce(context, ''))",
            persisted=True,
        ),
        deferred=True,
    )
    embedding: Mapped[list[float] | None] = mapped_column(deferred=True)

    technologies: Mapped[list[Technology]] = relationship(
        secondary=fact_technologies, order_by=Technology.name
    )
    variants: Mapped[list["FactVariant"]] = relationship(
        back_populates="fact", cascade="all, delete-orphan", passive_deletes=True
    )


class FactVariant(Base):
    __tablename__ = "fact_variants"

    id: Mapped[UUID] = _uuid_primary_key()
    fact_id: Mapped[UUID] = mapped_column(ForeignKey("facts.id", ondelete="CASCADE"), index=True)
    language: Mapped[Language] = mapped_column(enum_column(Language, "language"))
    angle: Mapped[Angle] = mapped_column(enum_column(Angle, "angle"))
    title: Mapped[str | None]
    text: Mapped[str]
    approved_at: Mapped[datetime | None]
    embedding: Mapped[list[float] | None] = mapped_column(deferred=True)

    fact: Mapped[Fact] = relationship(back_populates="variants")


role_text_facts = Table(
    "role_text_facts",
    Base.metadata,
    Column("role_text_id", ForeignKey("role_texts.id", ondelete="CASCADE"), primary_key=True),
    # Without CASCADE: a text must not lose in silence a fact that supports it.
    Column("fact_id", ForeignKey("facts.id"), primary_key=True),
)


class RoleText(Base):
    """The headlines and summaries that the maintainer writes, one per role and language."""

    __tablename__ = "role_texts"
    __table_args__ = (
        UniqueConstraint("section", "role", "language"),
        CheckConstraint("section IN ('headline', 'summary')", name="written_by_hand"),
    )

    id: Mapped[UUID] = _uuid_primary_key()
    section: Mapped[Section] = mapped_column(enum_column(Section, "section"))
    role: Mapped[Role] = mapped_column(enum_column(Role, "role"))
    language: Mapped[Language] = mapped_column(enum_column(Language, "language"))
    text: Mapped[str]
    approved_at: Mapped[datetime | None]

    facts: Mapped[list[Fact]] = relationship(secondary=role_text_facts, order_by=Fact.id)

    @property
    def fact_ids(self) -> tuple[UUID, ...]:
        return tuple(sorted(fact.id for fact in self.facts))


class Posting(Base):
    __tablename__ = "postings"
    __table_args__ = (
        CheckConstraint("source = 'pasted' OR url IS NOT NULL", name="fetched_has_url"),
    )

    id: Mapped[UUID] = _uuid_primary_key()
    source: Mapped[PostingSource] = mapped_column(enum_column(PostingSource, "source"))
    url: Mapped[str | None]
    company: Mapped[str | None]
    title: Mapped[str | None]
    seniority: Mapped[str | None]
    location: Mapped[str | None]
    raw_text: Mapped[str]
    fetched_at: Mapped[datetime] = mapped_column(server_default=func.now())

    requirements: Mapped[list["Requirement"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class Requirement(Base):
    __tablename__ = "requirements"

    id: Mapped[UUID] = _uuid_primary_key()
    posting_id: Mapped[UUID] = mapped_column(
        ForeignKey("postings.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[RequirementKind] = mapped_column(enum_column(RequirementKind, "kind"))
    text: Mapped[str]
    technologies: Mapped[list[str]] = mapped_column(server_default=sql("'{}'"))
    embedding: Mapped[list[float] | None] = mapped_column(deferred=True)


class Coverage(Base):
    __tablename__ = "coverage"

    # The primary key is the requirement, so each one has at most one coverage row.
    requirement_id: Mapped[UUID] = mapped_column(
        ForeignKey("requirements.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[CoverageStatus] = mapped_column(enum_column(CoverageStatus, "status"))
    rationale: Mapped[str]


class CoverageFact(Base):
    __tablename__ = "coverage_facts"

    requirement_id: Mapped[UUID] = mapped_column(
        ForeignKey("coverage.requirement_id", ondelete="CASCADE"), primary_key=True
    )
    fact_id: Mapped[UUID] = mapped_column(ForeignKey("facts.id"), primary_key=True)
    score: Mapped[float]


class CVVersion(Base):
    __tablename__ = "cv_versions"
    __table_args__ = (
        CheckConstraint("(status = 'draft') = (approved_at IS NULL)", name="approval_recorded"),
    )

    id: Mapped[UUID] = _uuid_primary_key()
    posting_id: Mapped[UUID] = mapped_column(ForeignKey("postings.id"), index=True)
    base_cv_id: Mapped[UUID | None] = mapped_column(ForeignKey("base_cvs.id"))
    template: Mapped[str]
    language: Mapped[Language] = mapped_column(enum_column(Language, "language"))
    markdown: Mapped[str]
    pdf_key: Mapped[str | None]
    status: Mapped[CVStatus] = mapped_column(enum_column(CVStatus, "status"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    approved_at: Mapped[datetime | None]


class CVLine(Base):
    __tablename__ = "cv_lines"
    __table_args__ = (
        UniqueConstraint("cv_version_id", "section", "position"),
        CheckConstraint(
            "status <> 'accepted'"
            " OR (position IS NOT NULL AND rejection IS NULL AND cardinality(fact_ids) > 0)",
            name="accepted_is_grounded",
        ),
        CheckConstraint(
            "status <> 'dropped' OR (position IS NULL AND rejection IS NOT NULL)",
            name="dropped_is_explained",
        ),
        CheckConstraint(f"attempts BETWEEN 1 AND {MAX_LINE_ATTEMPTS}", name="attempts_range"),
    )

    id: Mapped[UUID] = _uuid_primary_key()
    cv_version_id: Mapped[UUID] = mapped_column(ForeignKey("cv_versions.id", ondelete="CASCADE"))
    section: Mapped[str]
    position: Mapped[int | None]
    text: Mapped[str]
    fact_ids: Mapped[list[UUID]]
    variant_ids: Mapped[list[UUID]] = mapped_column(server_default=sql("'{}'"))
    status: Mapped[LineStatus] = mapped_column(enum_column(LineStatus, "status"))
    attempts: Mapped[int]
    rejection: Mapped[Rejection | None] = mapped_column(PydanticJSONB(Rejection))


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[UUID] = _uuid_primary_key()
    posting_id: Mapped[UUID] = mapped_column(ForeignKey("postings.id"), index=True)
    cv_version_id: Mapped[UUID] = mapped_column(ForeignKey("cv_versions.id"), index=True)
    applied_at: Mapped[datetime]
    channel: Mapped[str]
    status: Mapped[ApplicationStatus] = mapped_column(enum_column(ApplicationStatus, "status"))
    notes: Mapped[str | None]
