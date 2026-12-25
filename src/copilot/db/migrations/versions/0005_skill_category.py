"""the group of each technology in the skills section

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-24 19:00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | None = None
depends_on: str | None = None

_CATEGORIES = ("languages", "backend", "frontend", "databases", "cloud_devops", "ai")


def upgrade() -> None:
    # Empty means the usual group of the name, so the stored technologies need no value.
    op.add_column("technologies", sa.Column("category", sa.String(length=32), nullable=True))
    listed = ", ".join(f"'{category}'" for category in _CATEGORIES)
    op.create_check_constraint(
        op.f("ck_technologies_category"), "technologies", f"category IN ({listed})"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_technologies_category"), "technologies")
    op.drop_column("technologies", "category")
