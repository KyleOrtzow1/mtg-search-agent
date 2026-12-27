"""Add users.banned_at, and an index for finding recent searches

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-12-26 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7b8c9d0e1f2"
down_revision: str | None = "f6a7b8c9d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("banned_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_search_sessions_created_at", "search_sessions", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_search_sessions_created_at", table_name="search_sessions")
    op.drop_column("users", "banned_at")
