"""Add deleted_account_searches, so deleting an account doesn't reset spending limits

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-12-26 01:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b8c9d0e1f2a3"
down_revision: str | None = "a7b8c9d0e1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "deleted_account_searches",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("account_hash", sa.String(length=64), nullable=False),
        sa.Column("cost_usd", sa.Numeric(precision=10, scale=6), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_deleted_account_searches_created_at", "deleted_account_searches", ["created_at"]
    )


def downgrade() -> None:
    op.drop_table("deleted_account_searches")
