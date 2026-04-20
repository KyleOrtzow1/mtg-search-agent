"""Add usage_stats, total_tokens, total_cost_usd to search_sessions

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-04-19 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3d4e5f6a7b8"
down_revision: str | None = "b2c3d4e5f6a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "search_sessions",
        sa.Column("usage_stats", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "search_sessions",
        sa.Column("total_tokens", sa.Integer(), nullable=True),
    )
    op.add_column(
        "search_sessions",
        sa.Column("total_cost_usd", sa.Numeric(10, 6), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("search_sessions", "total_cost_usd")
    op.drop_column("search_sessions", "total_tokens")
    op.drop_column("search_sessions", "usage_stats")
