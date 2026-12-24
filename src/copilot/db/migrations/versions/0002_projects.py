"""projects as a kind of fact

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24 00:30:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | None = None
depends_on: str | None = None

_KINDS = (
    "achievement",
    "responsibility",
    "education",
    "certification",
    "course",
    "spoken_language",
)
_KINDS_WITH_PROJECT = (*_KINDS[:2], "project", *_KINDS[2:])


def upgrade() -> None:
    _replace_kinds(_KINDS_WITH_PROJECT)
    op.create_check_constraint(
        op.f("ck_facts_project_has_start"), "facts", "kind <> 'project' OR start_date IS NOT NULL"
    )


def downgrade() -> None:
    # It fails if there are projects, on purpose: no other kind says what they are, and deleting
    # them is a decision for the maintainer.
    op.drop_constraint(op.f("ck_facts_project_has_start"), "facts", type_="check")
    _replace_kinds(_KINDS)


def _replace_kinds(kinds: tuple[str, ...]) -> None:
    op.drop_constraint(op.f("ck_facts_kind"), "facts", type_="check")
    op.create_check_constraint(op.f("ck_facts_kind"), "facts", sa.column("kind").in_(kinds))
