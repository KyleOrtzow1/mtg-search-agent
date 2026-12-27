"""Tests for deleting an account."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from app.auth.router import REFRESH_COOKIE_NAME
from app.main import app
from app.models import (
    Base,
    DeletedAccountSearch,
    RefreshToken,
    SearchResult,
    SearchSession,
    User,
    UserPreferences,
)
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.fixture(autouse=True)
def running() -> Iterator[dict[Any, Any]]:
    app.state.active_searches = {}
    yield app.state.active_searches
    del app.state.active_searches


async def _delete(client: AsyncClient, token: str) -> Response:
    return await client.delete("/api/auth/me", headers={"Authorization": f"Bearer {token}"})


async def _use_everything(db: AsyncSession, user: User) -> None:
    session = SearchSession(
        user_id=user.id,
        query_text="a private search",
        filters={},
        status="completed",
        total_cost_usd=Decimal("0.02"),
    )
    db.add(session)
    await db.flush()
    db.add_all(
        [
            SearchResult(
                session_id=session.id,
                card_id="c",
                name="Card",
                type_line="Creature",
                colors=[],
                color_identity=[],
                cmc=1,
                power_score=1,
                relevant=True,
                reasoning="r",
            ),
            UserPreferences(user_id=user.id),
            RefreshToken(
                user_id=user.id,
                token_hash=uuid4().hex,
                expires_at=datetime.now(UTC) + timedelta(days=1),
            ),
        ]
    )
    await db.flush()


async def _rows(db: AsyncSession) -> dict[str, int]:
    return {
        table.name: await db.scalar(select(func.count()).select_from(table)) or 0
        for table in Base.metadata.sorted_tables
    }


async def test_deletes_everything_and_keeps_other_accounts(
    client: AsyncClient, authenticated_user: tuple[User, str], db_session: AsyncSession
) -> None:
    user, token = authenticated_user
    other = User(google_sub="other", email="other@example.com", name="Other")
    db_session.add(other)
    await db_session.flush()
    await _use_everything(db_session, other)
    only_other = await _rows(db_session)
    only_other["users"] -= 1
    await _use_everything(db_session, user)

    resp = await _delete(client, token)

    assert resp.status_code == 204, resp.text
    assert f'{REFRESH_COOKIE_NAME}=""' in resp.headers["set-cookie"]
    # Every table, so that one added later can't be forgotten
    assert await _rows(db_session) == only_other | {"deleted_account_searches": 1}
    kept = await db_session.scalar(select(DeletedAccountSearch))
    assert kept is not None
    assert user.google_sub not in kept.account_hash
    assert (await _delete(client, token)).status_code == 401


async def test_refuses_while_a_search_is_running(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
    running: dict[Any, Any],
) -> None:
    user, token = authenticated_user
    running[user.id] = object()
    resp = await _delete(client, token)
    assert resp.status_code == 409
    assert "search running" in resp.json()["detail"]

    del running[user.id]
    assert (await _delete(client, token)).status_code == 204


async def test_blocked_account_cannot_clear_its_block(
    client: AsyncClient, authenticated_user: tuple[User, str], db_session: AsyncSession
) -> None:
    user, token = authenticated_user
    user.banned_at = datetime.now(UTC)
    await db_session.flush()
    assert (await _delete(client, token)).status_code == 403
    assert await db_session.scalar(select(User.id).where(User.id == user.id)) == user.id


async def test_needs_signing_in(client: AsyncClient) -> None:
    assert (await client.delete("/api/auth/me")).status_code == 401
