"""initial schema

Revision ID: 0001
Revises: nothing
Create Date: 2026-12-22 19:16:09.805908
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "base_cvs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "language",
            sa.Enum(
                "en", "es", name="language", native_enum=False, create_constraint=True, length=32
            ),
            nullable=False,
        ),
        sa.Column("markdown", sa.Text(), nullable=False),
        sa.Column("source_sha256", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "imported_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_base_cvs_source_sha256_format")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_base_cvs")),
        sa.UniqueConstraint(
            "language", "source_sha256", name=op.f("uq_base_cvs_language_source_sha256")
        ),
    )
    op.create_index(
        "uq_base_cvs_active_language",
        "base_cvs",
        ["language"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )
    op.create_table(
        "facts",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "achievement",
                "responsibility",
                "education",
                "certification",
                "course",
                "spoken_language",
                name="kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "language",
            sa.Enum(
                "en", "es", name="language", native_enum=False, create_constraint=True, length=32
            ),
            nullable=False,
        ),
        sa.Column("organization", sa.Text(), nullable=True),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column(
            "date_precision",
            sa.Enum(
                "year",
                "month",
                "day",
                name="date_precision",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("context", sa.Text(), nullable=True),
        sa.Column(
            "metrics", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "evidence", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "source",
            sa.Enum(
                "import",
                "cli",
                "mcp",
                name="source",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "tsv",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector(CASE language WHEN 'es' THEN 'spanish'::regconfig ELSE 'english'::regconfig END, coalesce(title, '') || ' ' || coalesce(organization, '') || ' ' || summary || ' ' || coalesce(context, ''))",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column("embedding", VECTOR(dim=1024), nullable=True),
        sa.CheckConstraint(
            "date_precision <> 'year' OR (extract(month FROM coalesce(start_date, '2000-01-01')) = 1 AND extract(month FROM coalesce(end_date, '2000-01-01')) = 1 AND extract(month FROM coalesce(expires_on, '2000-01-01')) = 1)",
            name=op.f("ck_facts_unknown_month_is_january"),
        ),
        sa.CheckConstraint(
            "date_precision = 'day' OR (extract(day FROM coalesce(start_date, '2000-01-01')) = 1 AND extract(day FROM coalesce(end_date, '2000-01-01')) = 1 AND extract(day FROM coalesce(expires_on, '2000-01-01')) = 1)",
            name=op.f("ck_facts_unknown_day_is_first"),
        ),
        sa.CheckConstraint(
            "kind <> 'certification' OR end_date IS NOT NULL",
            name=op.f("ck_facts_certification_has_issue_date"),
        ),
        sa.CheckConstraint(
            "kind <> 'spoken_language' OR num_nonnulls(organization, start_date, end_date, expires_on) = 0",
            name=op.f("ck_facts_spoken_language_is_bare"),
        ),
        sa.CheckConstraint(
            "kind = 'certification' OR expires_on IS NULL",
            name=op.f("ck_facts_only_certifications_expire"),
        ),
        sa.CheckConstraint(
            "kind IN ('achievement', 'responsibility') OR title IS NOT NULL",
            name=op.f("ck_facts_credential_has_title"),
        ),
        sa.CheckConstraint(
            "kind NOT IN ('achievement', 'responsibility') OR start_date IS NOT NULL",
            name=op.f("ck_facts_work_has_start"),
        ),
        sa.CheckConstraint(
            "(date_precision IS NULL) = (num_nonnulls(start_date, end_date, expires_on) = 0)",
            name=op.f("ck_facts_precision_with_dates"),
        ),
        sa.CheckConstraint("end_date >= start_date", name=op.f("ck_facts_end_after_start")),
        sa.CheckConstraint("expires_on >= end_date", name=op.f("ck_facts_expires_after_issue")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_facts")),
    )
    op.create_table(
        "postings",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "source",
            sa.Enum(
                "pasted",
                "greenhouse",
                "lever",
                "ashby",
                name="source",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("company", sa.Text(), nullable=True),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("seniority", sa.Text(), nullable=True),
        sa.Column("location", sa.Text(), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source = 'pasted' OR url IS NOT NULL", name=op.f("ck_postings_fetched_has_url")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_postings")),
    )
    op.create_table(
        "profile",
        sa.Column("id", sa.SmallInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("location", sa.Text(), nullable=True),
        sa.Column(
            "links", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_profile_single_row")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_profile")),
    )
    op.create_table(
        "technologies",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("aliases", sa.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_technologies")),
    )
    op.create_index(
        "uq_technologies_lower_name",
        "technologies",
        [sa.literal_column("lower(name)")],
        unique=True,
    )
    op.create_table(
        "cv_versions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("posting_id", sa.Uuid(), nullable=False),
        sa.Column("base_cv_id", sa.Uuid(), nullable=True),
        sa.Column("template", sa.Text(), nullable=False),
        sa.Column(
            "language",
            sa.Enum(
                "en", "es", name="language", native_enum=False, create_constraint=True, length=32
            ),
            nullable=False,
        ),
        sa.Column("markdown", sa.Text(), nullable=False),
        sa.Column("pdf_key", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "draft",
                "approved",
                "sent",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(status = 'draft') = (approved_at IS NULL)",
            name=op.f("ck_cv_versions_approval_recorded"),
        ),
        sa.ForeignKeyConstraint(
            ["base_cv_id"], ["base_cvs.id"], name=op.f("fk_cv_versions_base_cv_id_base_cvs")
        ),
        sa.ForeignKeyConstraint(
            ["posting_id"], ["postings.id"], name=op.f("fk_cv_versions_posting_id_postings")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cv_versions")),
    )
    op.create_index(op.f("ix_cv_versions_posting_id"), "cv_versions", ["posting_id"], unique=False)
    op.create_table(
        "fact_technologies",
        sa.Column("fact_id", sa.Uuid(), nullable=False),
        sa.Column("technology_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["fact_id"],
            ["facts.id"],
            name=op.f("fk_fact_technologies_fact_id_facts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["technology_id"],
            ["technologies.id"],
            name=op.f("fk_fact_technologies_technology_id_technologies"),
        ),
        sa.PrimaryKeyConstraint("fact_id", "technology_id", name=op.f("pk_fact_technologies")),
    )
    op.create_table(
        "fact_variants",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("fact_id", sa.Uuid(), nullable=False),
        sa.Column(
            "language",
            sa.Enum(
                "en", "es", name="language", native_enum=False, create_constraint=True, length=32
            ),
            nullable=False,
        ),
        sa.Column(
            "angle",
            sa.Enum(
                "backend",
                "cloud",
                "ai",
                "full_stack",
                "any",
                name="angle",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("embedding", VECTOR(dim=1024), nullable=True),
        sa.ForeignKeyConstraint(
            ["fact_id"],
            ["facts.id"],
            name=op.f("fk_fact_variants_fact_id_facts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fact_variants")),
    )
    op.create_index(op.f("ix_fact_variants_fact_id"), "fact_variants", ["fact_id"], unique=False)
    op.create_table(
        "requirements",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("posting_id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "must", "nice", name="kind", native_enum=False, create_constraint=True, length=32
            ),
            nullable=False,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "technologies", sa.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.Column("embedding", VECTOR(dim=1024), nullable=True),
        sa.ForeignKeyConstraint(
            ["posting_id"],
            ["postings.id"],
            name=op.f("fk_requirements_posting_id_postings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_requirements")),
    )
    op.create_index(
        op.f("ix_requirements_posting_id"), "requirements", ["posting_id"], unique=False
    )
    op.create_table(
        "applications",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("posting_id", sa.Uuid(), nullable=False),
        sa.Column("cv_version_id", sa.Uuid(), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "applied",
                "interviewing",
                "offer",
                "rejected",
                "withdrawn",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["cv_version_id"],
            ["cv_versions.id"],
            name=op.f("fk_applications_cv_version_id_cv_versions"),
        ),
        sa.ForeignKeyConstraint(
            ["posting_id"], ["postings.id"], name=op.f("fk_applications_posting_id_postings")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_applications")),
    )
    op.create_index(
        op.f("ix_applications_cv_version_id"), "applications", ["cv_version_id"], unique=False
    )
    op.create_index(
        op.f("ix_applications_posting_id"), "applications", ["posting_id"], unique=False
    )
    op.create_table(
        "coverage",
        sa.Column("requirement_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "covered",
                "partial",
                "gap",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["requirement_id"],
            ["requirements.id"],
            name=op.f("fk_coverage_requirement_id_requirements"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("requirement_id", name=op.f("pk_coverage")),
    )
    op.create_table(
        "cv_lines",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("cv_version_id", sa.Uuid(), nullable=False),
        sa.Column("section", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("fact_ids", sa.ARRAY(sa.Uuid()), nullable=False),
        sa.Column(
            "variant_ids", sa.ARRAY(sa.Uuid()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.Column(
            "status",
            sa.Enum(
                "accepted",
                "dropped",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("rejection", postgresql.JSONB(), nullable=True),
        sa.CheckConstraint(
            "status <> 'accepted' OR (position IS NOT NULL AND rejection IS NULL AND cardinality(fact_ids) > 0)",
            name=op.f("ck_cv_lines_accepted_is_grounded"),
        ),
        sa.CheckConstraint(
            "status <> 'dropped' OR (position IS NULL AND rejection IS NOT NULL)",
            name=op.f("ck_cv_lines_dropped_is_explained"),
        ),
        sa.CheckConstraint("attempts BETWEEN 1 AND 3", name=op.f("ck_cv_lines_attempts_range")),
        sa.ForeignKeyConstraint(
            ["cv_version_id"],
            ["cv_versions.id"],
            name=op.f("fk_cv_lines_cv_version_id_cv_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cv_lines")),
        sa.UniqueConstraint(
            "cv_version_id",
            "section",
            "position",
            name=op.f("uq_cv_lines_cv_version_id_section_position"),
        ),
    )
    op.create_table(
        "coverage_facts",
        sa.Column("requirement_id", sa.Uuid(), nullable=False),
        sa.Column("fact_id", sa.Uuid(), nullable=False),
        sa.Column("score", sa.Double(), nullable=False),
        sa.ForeignKeyConstraint(
            ["fact_id"], ["facts.id"], name=op.f("fk_coverage_facts_fact_id_facts")
        ),
        sa.ForeignKeyConstraint(
            ["requirement_id"],
            ["coverage.requirement_id"],
            name=op.f("fk_coverage_facts_requirement_id_coverage"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("requirement_id", "fact_id", name=op.f("pk_coverage_facts")),
    )


def downgrade() -> None:
    # The vector extension stays: other schemas in the database may be using it.
    op.drop_table("coverage_facts")
    op.drop_table("cv_lines")
    op.drop_table("coverage")
    op.drop_index(op.f("ix_applications_posting_id"), table_name="applications")
    op.drop_index(op.f("ix_applications_cv_version_id"), table_name="applications")
    op.drop_table("applications")
    op.drop_index(op.f("ix_requirements_posting_id"), table_name="requirements")
    op.drop_table("requirements")
    op.drop_index(op.f("ix_fact_variants_fact_id"), table_name="fact_variants")
    op.drop_table("fact_variants")
    op.drop_table("fact_technologies")
    op.drop_index(op.f("ix_cv_versions_posting_id"), table_name="cv_versions")
    op.drop_table("cv_versions")
    op.drop_index("uq_technologies_lower_name", table_name="technologies")
    op.drop_table("technologies")
    op.drop_table("profile")
    op.drop_table("postings")
    op.drop_table("facts")
    op.drop_index(
        "uq_base_cvs_active_language", table_name="base_cvs", postgresql_where=sa.text("is_active")
    )
    op.drop_table("base_cvs")
