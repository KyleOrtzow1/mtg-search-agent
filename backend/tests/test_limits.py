"""Tests for the caps on what searches may cost."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from app.admin import recent_deleted_usage, recent_usage
from app.config import Settings, get_settings
from app.models import DeletedAccountSearch, SearchSession, User
from app.search.limits import (
    SITE_BUDGET_SPENT,
    keep_usage_of_deleted_account,
    search_refusal,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


def _settings(**changes: object) -> Settings:
    limits = {
        "searches_per_user_per_day": 3,
        "site_daily_budget_usd": 1.0,
        "search_cost_reserve_usd": 0.1,
    }
    return get_settings().model_copy(update=limits | changes)


async def _user(db: AsyncSession) -> User:
    user = User(google_sub=f"sub-{uuid4()}", email=f"{uuid4()}@example.com", name="Test")
    db.add(user)
    await db.flush()
    return user


async def _searched(
    db: AsyncSession,
    user: User,
    status: str = "completed",
    cost: float | None = 0.02,
    hours_ago: float = 1,
) -> None:
    db.add(
        SearchSession(
            user_id=user.id,
            query_text="q",
            filters={},
            status=status,
            total_cost_usd=None if cost is None else Decimal(str(cost)),
            created_at=datetime.now(UTC) - timedelta(hours=hours_ago),
        )
    )
    await db.flush()


async def test_first_search_is_allowed(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    assert await search_refusal(db_session, user, [user.id], _settings()) is None


async def test_stopped_and_failed_searches_count(db_session: AsyncSession) -> None:
    user, other = await _user(db_session), await _user(db_session)
    for status in ("completed", "cancelled", "error"):
        await _searched(db_session, user, status)

    refusal = await search_refusal(db_session, user, [user.id], _settings())
    assert refusal is not None
    assert "all 3" in refusal
    assert await search_refusal(db_session, other, [other.id], _settings()) is None


async def test_invited_people_have_no_limit_of_their_own(db_session: AsyncSession) -> None:
    invited, other = await _user(db_session), await _user(db_session)
    settings = _settings(open_signup=True, beta_whitelist_emails=invited.email.upper())
    for user in (invited, other):
        for _ in range(3):
            await _searched(db_session, user)

    assert await search_refusal(db_session, invited, [invited.id], settings) is None
    refusal = await search_refusal(db_session, other, [other.id], settings)
    assert refusal is not None
    assert "all 3" in refusal


async def test_site_budget_applies_to_invited_people(db_session: AsyncSession) -> None:
    invited = await _user(db_session)
    await _searched(db_session, invited, cost=1)
    settings = _settings(beta_whitelist_emails=invited.email)
    refusal = await search_refusal(db_session, invited, [invited.id], settings)
    assert refusal == SITE_BUDGET_SPENT


async def test_old_searches_and_free_failures_do_not_count(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    for _ in range(3):
        await _searched(db_session, user, hours_ago=25, cost=5)
        await _searched(db_session, user, "error", cost=None)
    assert await search_refusal(db_session, user, [user.id], _settings()) is None


@pytest.mark.parametrize(("spent", "refused"), [(0.9, False), (0.91, True)])
async def test_site_budget_is_shared(db_session: AsyncSession, spent: float, refused: bool) -> None:
    spender, user = await _user(db_session), await _user(db_session)
    await _searched(db_session, spender, cost=spent)

    # The search being asked for is expected to cost 0.10 of the 1.00.
    refusal = await search_refusal(db_session, user, [user.id], _settings())
    assert refusal == (SITE_BUDGET_SPENT if refused else None)


async def test_running_searches_reserve_part_of_the_budget(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    nine_others = [uuid4() for _ in range(9)]
    assert await search_refusal(db_session, user, [user.id, *nine_others], _settings()) is None

    # One more, cut off by a restart, so nothing is known about what it cost
    await _searched(db_session, await _user(db_session), "in_progress", cost=None)
    refusal = await search_refusal(db_session, user, [user.id, *nine_others], _settings())
    assert refusal == SITE_BUDGET_SPENT


async def test_recent_usage_lists_the_most_expensive_first(db_session: AsyncSession) -> None:
    small, big = await _user(db_session), await _user(db_session)
    big.banned_at = datetime.now(UTC)
    await _searched(db_session, small)
    await _searched(db_session, big, cost=0.5)
    await _searched(db_session, big, "in_progress", cost=None)
    assert await recent_usage(db_session) == [
        (big.email, True, 2, 0.5),
        (small.email, False, 1, 0.02),
    ]


async def _delete_and_return(db: AsyncSession, user: User) -> User:
    """Delete an account, then sign in again with the same Google account."""
    await keep_usage_of_deleted_account(db, user, _settings())
    await db.delete(user)
    await db.flush()
    again = User(google_sub=user.google_sub, email=user.email, name=user.name)
    db.add(again)
    await db.flush()
    return again


async def test_deleting_an_account_does_not_reset_its_limit(db_session: AsyncSession) -> None:
    user, other = await _user(db_session), await _user(db_session)
    for _ in range(3):
        await _searched(db_session, user)
    again = await _delete_and_return(db_session, user)

    refusal = await search_refusal(db_session, again, [again.id], _settings())
    assert refusal is not None
    assert "all 3" in refusal
    assert await search_refusal(db_session, other, [other.id], _settings()) is None


async def test_deleting_an_account_does_not_refill_the_site_budget(
    db_session: AsyncSession,
) -> None:
    spender, user = await _user(db_session), await _user(db_session)
    await _searched(db_session, spender, cost=0.85)
    # Cut off by a restart, so it counts as the 0.10 reserve
    await _searched(db_session, spender, "in_progress", cost=None)
    await _delete_and_return(db_session, spender)

    assert await recent_deleted_usage(db_session) == (2, pytest.approx(0.95))
    refusal = await search_refusal(db_session, user, [user.id], _settings())
    assert refusal == SITE_BUDGET_SPENT


async def test_usage_of_deleted_accounts_is_forgotten_after_a_day(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    await _searched(db_session, user, hours_ago=25)
    await _searched(db_session, user, "error", cost=None)
    await _delete_and_return(db_session, user)
    db_session.add(
        DeletedAccountSearch(
            account_hash="x", cost_usd=Decimal(5), created_at=datetime.now(UTC) - timedelta(days=2)
        )
    )
    await db_session.flush()

    other = await _user(db_session)
    assert await search_refusal(db_session, other, [other.id], _settings()) is None
    assert await db_session.scalar(select(func.count(DeletedAccountSearch.id))) == 0
