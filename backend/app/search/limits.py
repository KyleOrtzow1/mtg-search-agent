"""Caps on what searches may cost. Every search is paid for by the site's owner.

These count searches that failed or were stopped as well, because those cost money too. They
rely on what each search reports it spent, so the last line of defence is a credit limit set on
the OpenRouter key itself.
"""

import hmac
from collections.abc import Collection
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, case, delete, func, insert, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access import is_invited
from app.config import Settings
from app.models import DeletedAccountSearch, SearchSession, User

SITE_BUSY = "The site is busy right now. Try again in a minute."
SITE_BUDGET_SPENT = "The site has reached its search limit for today. Try again later."
_WINDOW = timedelta(hours=24)

# A search that failed before it spent anything doesn't count.
_counts = or_(SearchSession.status != "error", SearchSession.total_cost_usd.is_not(None))


def _account_hash(user: User, settings: Settings) -> str:
    """The same for the same Google account, and useless without the site's secret."""
    return hmac.digest(settings.jwt_secret.encode(), user.google_sub.encode(), "sha256").hex()


async def _forget_old_deleted_accounts(db: AsyncSession, since: datetime) -> None:
    await db.execute(delete(DeletedAccountSearch).where(DeletedAccountSearch.created_at < since))


async def keep_usage_of_deleted_account(db: AsyncSession, user: User, settings: Settings) -> None:
    """Note what this user's recent searches cost, just before their account is deleted."""
    since = datetime.now(UTC) - _WINDOW
    await _forget_old_deleted_accounts(db, since)
    unknown_cost = case(
        (SearchSession.status == "in_progress", settings.search_cost_reserve_usd), else_=0
    )
    await db.execute(
        insert(DeletedAccountSearch).from_select(
            ["id", "account_hash", "cost_usd", "created_at"],
            select(
                SearchSession.id,
                literal(_account_hash(user, settings)),
                func.coalesce(SearchSession.total_cost_usd, unknown_cost),
                SearchSession.created_at,
            ).where(SearchSession.user_id == user.id, SearchSession.created_at >= since, _counts),
        )
    )


async def search_refusal(
    db: AsyncSession, user: User, running_user_ids: Collection[UUID], settings: Settings
) -> str | None:
    """Why this user can't search now, or None if they can.

    `running_user_ids` is everyone with a search running, including the one asking. People on the
    invite list have no limit of their own, but the site's budget still applies to them.
    """
    since = datetime.now(UTC) - _WINDOW
    await _forget_old_deleted_accounts(db, since)
    deleted_searches, deleted_spent = (
        await db.execute(
            select(
                func.count().filter(
                    DeletedAccountSearch.account_hash == _account_hash(user, settings)
                ),
                func.coalesce(func.sum(DeletedAccountSearch.cost_usd), 0),
            )
        )
    ).one()
    cost = SearchSession.total_cost_usd
    unfinished = SearchSession.status == "in_progress"

    searches = await db.scalar(
        select(func.count()).where(
            SearchSession.user_id == user.id, SearchSession.created_at >= since, _counts
        )
    )
    limit = settings.searches_per_user_per_day
    if (searches or 0) + deleted_searches >= limit and not is_invited(user.email, settings):
        return f"You’ve used all {limit} of your searches for the last 24 hours. Try again later."

    # A search only reports its cost at the end. Until then, assume it costs the reserve. Ones
    # that are unfinished but not running were cut off by a restart.
    spent, cut_off = (
        await db.execute(
            select(
                func.coalesce(func.sum(cost), 0),
                func.count().filter(
                    and_(unfinished, SearchSession.user_id.not_in(running_user_ids))
                ),
            ).where(SearchSession.created_at >= since)
        )
    ).one()
    reserved = settings.search_cost_reserve_usd * (cut_off + len(running_user_ids))
    if float(spent + deleted_spent) + reserved > settings.site_daily_budget_usd:
        return SITE_BUDGET_SPENT
    return None
