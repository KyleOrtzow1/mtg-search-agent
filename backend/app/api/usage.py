from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.models import User
from app.models.search_session import SearchSession as SearchSessionModel
from app.schemas.usage import UsageSummary, WindowUsage

router = APIRouter(prefix="/api/usage", tags=["usage"])


@router.get("/summary", response_model=UsageSummary)
async def get_usage_summary(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UsageSummary:
    now = datetime.now(UTC)
    cutoff_30d = now - timedelta(days=30)
    cutoff_7d = now - timedelta(days=7)
    cutoff_24h = now - timedelta(hours=24)

    base = (
        SearchSessionModel.user_id == current_user.id,
        SearchSessionModel.status == "completed",
    )

    def _window_tokens(cutoff: datetime | None):
        col = SearchSessionModel.total_tokens
        if cutoff is None:
            return func.coalesce(func.sum(col), 0)
        return func.coalesce(
            func.sum(case((SearchSessionModel.created_at >= cutoff, col), else_=0)),
            0,
        )

    def _window_cost(cutoff: datetime | None):
        col = SearchSessionModel.total_cost_usd
        if cutoff is None:
            return func.coalesce(func.sum(col), 0)
        return func.coalesce(
            func.sum(case((SearchSessionModel.created_at >= cutoff, col), else_=0)),
            0,
        )

    q = select(
        _window_tokens(None).label("all_tokens"),
        _window_cost(None).label("all_cost"),
        _window_tokens(cutoff_30d).label("tokens_30d"),
        _window_cost(cutoff_30d).label("cost_30d"),
        _window_tokens(cutoff_7d).label("tokens_7d"),
        _window_cost(cutoff_7d).label("cost_7d"),
        _window_tokens(cutoff_24h).label("tokens_24h"),
        _window_cost(cutoff_24h).label("cost_24h"),
    ).where(*base)

    row = (await db.execute(q)).one()

    return UsageSummary(
        all_time=WindowUsage(total_tokens=row.all_tokens, total_cost_usd=float(row.all_cost)),
        last_30_days=WindowUsage(total_tokens=row.tokens_30d, total_cost_usd=float(row.cost_30d)),
        last_7_days=WindowUsage(total_tokens=row.tokens_7d, total_cost_usd=float(row.cost_7d)),
        last_24_hours=WindowUsage(total_tokens=row.tokens_24h, total_cost_usd=float(row.cost_24h)),
    )
