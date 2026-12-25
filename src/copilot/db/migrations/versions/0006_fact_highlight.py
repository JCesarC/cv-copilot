"""the facts that the maintainer wants to show first

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25 19:00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "facts",
        sa.Column("highlight", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_facts_highlight_is_practice"),
        "facts",
        "NOT highlight OR kind IN ('achievement', 'responsibility', 'project')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_facts_highlight_is_practice"), "facts")
    op.drop_column("facts", "highlight")
