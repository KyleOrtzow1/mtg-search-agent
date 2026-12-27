import uuid
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import DateTime, Numeric, String
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class DeletedAccountSearch(Base):
    """What a recent search by a since-deleted account cost.

    Without this, deleting an account and signing in again would reset the spending limits. It
    holds nothing about the search itself, and the account only as a keyed hash.
    """

    __tablename__ = "deleted_account_searches"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 6), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
