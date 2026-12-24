"""headlines next to summaries, in one table

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-24 07:30:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | None = None
depends_on: str | None = None

_ROLES = ("software", "backend", "cloud", "ai", "full_stack")
_SECTIONS = (
    *("headline", "summary", "skills", "experience", "projects", "education"),
    *("credentials", "languages"),
)


def _enum(name: str, values: tuple[str, ...]) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def _create_tables(table: str, link: str, link_id: str, *, has_section: bool) -> None:
    section: sa.Column[str] = sa.Column("section", _enum("section", _SECTIONS), nullable=False)
    unique = ["section", "role", "language"] if has_section else ["role", "language"]
    checks = [
        sa.CheckConstraint(
            "section IN ('headline', 'summary')", name=op.f(f"ck_{table}_written_by_hand")
        )
    ]
    op.create_table(
        table,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        *([section] if has_section else []),
        sa.Column("role", _enum("role", _ROLES), nullable=False),
        sa.Column("language", _enum("language", ("en", "es")), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        *(checks if has_section else []),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.UniqueConstraint(*unique, name=op.f(f"uq_{table}_{'_'.join(unique)}")),
    )
    op.create_table(
        link,
        sa.Column(link_id, sa.Uuid(), nullable=False),
        sa.Column("fact_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["fact_id"], ["facts.id"], name=op.f(f"fk_{link}_fact_id_facts")),
        sa.ForeignKeyConstraint(
            [link_id],
            [f"{table}.id"],
            name=op.f(f"fk_{link}_{link_id}_{table}"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(link_id, "fact_id", name=op.f(f"pk_{link}")),
    )


def upgrade() -> None:
    # New tables and a copy, so that the constraints are named as a new database would name them.
    # The summaries keep their IDs and their approval.
    _create_tables("role_texts", "role_text_facts", "role_text_id", has_section=True)
    op.execute(
        "INSERT INTO role_texts (id, section, role, language, text, approved_at) "
        "SELECT id, 'summary', role, language, text, approved_at FROM summaries"
    )
    op.execute(
        "INSERT INTO role_text_facts (role_text_id, fact_id) "
        "SELECT summary_id, fact_id FROM summary_facts"
    )
    op.drop_table("summary_facts")
    op.drop_table("summaries")


def downgrade() -> None:
    # The headlines are lost. They are in the profile file, and only need approval again.
    _create_tables("summaries", "summary_facts", "summary_id", has_section=False)
    op.execute(
        "INSERT INTO summaries (id, role, language, text, approved_at) "
        "SELECT id, role, language, text, approved_at FROM role_texts WHERE section = 'summary'"
    )
    op.execute(
        "INSERT INTO summary_facts (summary_id, fact_id) "
        "SELECT role_text_id, fact_id FROM role_text_facts "
        "JOIN role_texts ON role_texts.id = role_text_id WHERE section = 'summary'"
    )
    op.drop_table("role_text_facts")
    op.drop_table("role_texts")
