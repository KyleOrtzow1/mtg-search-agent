"""Add search_results table and color_filter_mode to user_preferences

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-04-15 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b2c3d4e5f6a7"
down_revision: str | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "search_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("card_id", sa.String(255), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("mana_cost", sa.String(255), nullable=False, server_default=""),
        sa.Column("type_line", sa.String(512), nullable=False),
        sa.Column("oracle_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("colors", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("color_identity", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("cmc", sa.Float(), nullable=False),
        sa.Column("power", sa.String(20), nullable=True),
        sa.Column("toughness", sa.String(20), nullable=True),
        sa.Column("loyalty", sa.String(20), nullable=True),
        sa.Column("image_uris", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("power_score", sa.Integer(), nullable=False),
        sa.Column("relevant", sa.Boolean(), nullable=False),
        sa.Column("reasoning", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["search_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_search_results_session_id", "search_results", ["session_id"])
    op.create_index(
        "ix_search_results_session_power_score",
        "search_results",
        ["session_id", "power_score"],
    )
    op.create_index(
        "ix_search_results_session_cmc",
        "search_results",
        ["session_id", "cmc"],
    )
    op.create_index(
        "ix_search_results_session_relevant",
        "search_results",
        ["session_id", "relevant"],
    )

    op.add_column(
        "user_preferences",
        sa.Column(
            "color_filter_mode",
            sa.String(20),
            nullable=False,
            server_default="identity",
        ),
    )


def downgrade() -> None:
    op.drop_column("user_preferences", "color_filter_mode")
    op.drop_index("ix_search_results_session_relevant", table_name="search_results")
    op.drop_index("ix_search_results_session_cmc", table_name="search_results")
    op.drop_index("ix_search_results_session_power_score", table_name="search_results")
    op.drop_index("ix_search_results_session_id", table_name="search_results")
    op.drop_table("search_results")
