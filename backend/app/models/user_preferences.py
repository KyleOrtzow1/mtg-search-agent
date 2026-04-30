import uuid
from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKeyConstraint, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._utils import _utcnow


class UserPreferences(Base):
    __tablename__ = "user_preferences"
    __table_args__ = (
        Index("ix_user_preferences_user_id", "user_id", unique=True),
        ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), nullable=False)
    colors: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    format: Mapped[str | None] = mapped_column(String(64), nullable=True)
    max_cmc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    card_types: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    color_filter_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="identity")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
