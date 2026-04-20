import uuid
from typing import Any
from uuid import UUID

from sqlalchemy import Boolean, Float, ForeignKeyConstraint, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class SearchResult(Base):
    __tablename__ = "search_results"
    __table_args__ = (
        ForeignKeyConstraint(["session_id"], ["search_sessions.id"], ondelete="CASCADE"),
        Index("ix_search_results_session_id", "session_id"),
        Index("ix_search_results_session_power_score", "session_id", "power_score"),
        Index("ix_search_results_session_cmc", "session_id", "cmc"),
        Index("ix_search_results_session_relevant", "session_id", "relevant"),
    )

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), nullable=False)
    card_id: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    mana_cost: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    type_line: Mapped[str] = mapped_column(String(512), nullable=False)
    oracle_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    colors: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    color_identity: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    cmc: Mapped[float] = mapped_column(Float, nullable=False)
    power: Mapped[str | None] = mapped_column(String(20), nullable=True)
    toughness: Mapped[str | None] = mapped_column(String(20), nullable=True)
    loyalty: Mapped[str | None] = mapped_column(String(20), nullable=True)
    image_uris: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    card_faces: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    power_score: Mapped[int] = mapped_column(Integer, nullable=False)
    relevant: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
