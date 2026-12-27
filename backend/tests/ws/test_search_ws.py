"""
Integration tests for the /ws/search WebSocket endpoint.

All tests use FakeOrchestrator (via the fake_orchestrator fixture) so no real
model or Scryfall calls are made. The real Postgres container is used for
user/session persistence.
"""

import asyncio
import contextlib
import json
from collections.abc import AsyncGenerator, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
import pytest_asyncio
from app.auth.jwt import create_access_token, create_refresh_token, hash_token_id
from app.auth.router import REFRESH_COOKIE_NAME
from app.config import get_settings
from app.dependencies import get_db
from app.main import app
from app.models import RefreshToken, SearchSession, User
from app.search.limits import SITE_BUSY
from app.ws.search import ActiveSearchEntry
from httpx_ws import WebSocketDisconnect, aconnect_ws
from httpx_ws.transport import ASGIWebSocketTransport
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .conftest import ws_connect

_START_SEARCH = json.dumps(
    {
        "type": "start_search",
        "query": "draw cards",
        "filters": {},
    }
)

_CANCEL = json.dumps({"type": "cancel"})

_WS_PATH = "/ws/search"


def _cookie_headers(token: str) -> dict[str, str]:
    return {"Cookie": f"{REFRESH_COOKIE_NAME}={token}"}


async def _stored_refresh_token(
    db_session: AsyncSession,
    user_id: UUID,
    *,
    expires_at: datetime | None = None,
    revoked_at: datetime | None = None,
) -> str:
    settings = get_settings()
    token, jti = create_refresh_token(user_id, settings)
    db_session.add(
        RefreshToken(
            user_id=user_id,
            token_hash=hash_token_id(jti),
            expires_at=expires_at
            or datetime.now(UTC) + timedelta(days=settings.jwt_refresh_token_expire_days),
            revoked_at=revoked_at,
        )
    )
    await db_session.flush()
    return token


# ---------------------------------------------------------------------------
# Auth tests
# ---------------------------------------------------------------------------


_TRUSTED_ORIGIN = "http://localhost:3000"
_ORIGIN_HEADERS = {"Origin": _TRUSTED_ORIGIN}


async def _assert_ws_closes_4401(
    *,
    headers: dict[str, str],
    path: str = _WS_PATH,
) -> None:
    disconnect: WebSocketDisconnect | None = None
    async with (
        httpx.AsyncClient(
            transport=ASGIWebSocketTransport(app=app),
            base_url="http://test",
        ) as client,
        aconnect_ws(path, client, headers=headers) as ws,
    ):
        with pytest.raises(WebSocketDisconnect) as exc_info:
            await ws.receive_text()
        disconnect = exc_info.value

    assert disconnect is not None
    assert disconnect.code == 4401
    assert disconnect.reason == ""


async def test_missing_token_closes_4401(ws_setup: None) -> None:
    await _assert_ws_closes_4401(headers=_ORIGIN_HEADERS)


async def test_invalid_token_closes_4401(ws_setup: None) -> None:
    await _assert_ws_closes_4401(
        headers={**_ORIGIN_HEADERS, **_cookie_headers("garbage.token.value")}
    )


async def test_query_token_without_cookie_closes_4401(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
) -> None:
    user, _refresh_token = authenticated_user
    settings = get_settings()
    access_token = create_access_token(user.id, settings)

    await _assert_ws_closes_4401(path=f"{_WS_PATH}?token={access_token}", headers=_ORIGIN_HEADERS)


async def test_unknown_user_closes_4401(ws_setup: None) -> None:
    """Valid JWT but for a user_id that doesn't exist in the DB."""
    settings = get_settings()
    token, _jti = create_refresh_token(uuid4(), settings)

    await _assert_ws_closes_4401(headers={**_ORIGIN_HEADERS, **_cookie_headers(token)})


async def test_refresh_jwt_without_active_db_row_closes_4401(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
) -> None:
    """A valid refresh JWT is not enough; its jti must be stored and active."""
    user, _stored_token = authenticated_user
    settings = get_settings()
    token, _jti = create_refresh_token(user.id, settings)

    await _assert_ws_closes_4401(headers={**_ORIGIN_HEADERS, **_cookie_headers(token)})


async def test_refresh_token_row_for_different_user_closes_4401(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    db_session: AsyncSession,
) -> None:
    """A stored jti is rejected when its row belongs to a different user."""
    user, _stored_token = authenticated_user
    other_user = User(
        google_sub=f"sub-{uuid4()}",
        email=f"other-{uuid4()}@example.com",
        name="Other User",
    )
    db_session.add(other_user)
    await db_session.flush()
    await db_session.refresh(other_user)

    settings = get_settings()
    token, jti = create_refresh_token(user.id, settings)
    db_session.add(
        RefreshToken(
            user_id=other_user.id,
            token_hash=hash_token_id(jti),
            expires_at=datetime.now(UTC) + timedelta(days=settings.jwt_refresh_token_expire_days),
        )
    )
    await db_session.flush()

    await _assert_ws_closes_4401(headers={**_ORIGIN_HEADERS, **_cookie_headers(token)})


async def test_revoked_refresh_token_closes_4401(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    db_session: AsyncSession,
) -> None:
    user, _stored_token = authenticated_user
    token = await _stored_refresh_token(db_session, user.id, revoked_at=datetime.now(UTC))

    await _assert_ws_closes_4401(headers={**_ORIGIN_HEADERS, **_cookie_headers(token)})


async def test_expired_refresh_token_row_closes_4401(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    db_session: AsyncSession,
) -> None:
    user, _stored_token = authenticated_user
    token = await _stored_refresh_token(
        db_session, user.id, expires_at=datetime.now(UTC) - timedelta(seconds=1)
    )

    await _assert_ws_closes_4401(headers={**_ORIGIN_HEADERS, **_cookie_headers(token)})


# ---------------------------------------------------------------------------
# Origin validation tests
# ---------------------------------------------------------------------------


async def test_missing_origin_closes(ws_setup: None) -> None:
    with pytest.raises(Exception):  # noqa: B017
        async with httpx.AsyncClient(
            transport=ASGIWebSocketTransport(app=app),
            base_url="http://test",
        ) as client:
            async with aconnect_ws(_WS_PATH, client) as ws:
                await ws.receive_text()


async def test_untrusted_origin_closes(ws_setup: None) -> None:
    with pytest.raises(Exception):  # noqa: B017
        async with httpx.AsyncClient(
            transport=ASGIWebSocketTransport(app=app),
            base_url="http://test",
        ) as client:
            async with aconnect_ws(
                _WS_PATH, client, headers={"Origin": "http://evil.example.com"}
            ) as ws:
                await ws.receive_text()


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


async def test_happy_path_start_then_complete(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    fake_orchestrator: Any,
) -> None:
    _user, token = authenticated_user

    # Let the orchestrator finish immediately
    fake_orchestrator.finish_event.set()

    async with ws_connect(token) as ws:
        await ws.send_text(_START_SEARCH)

        search_started = json.loads(await ws.receive_text())
        assert search_started["type"] == "search_started"

        search_complete = json.loads(await ws.receive_text())
        assert search_complete["type"] == "search_complete"


async def test_query_over_configured_max_length_rejected_before_search(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    fake_orchestrator: Any,
) -> None:
    _user, token = authenticated_user
    settings = get_settings()
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"search_query_max_length": 10}
    )
    try:
        async with ws_connect(token) as ws:
            await ws.send_text(
                json.dumps(
                    {
                        "type": "start_search",
                        "query": "x" * 11,
                        "filters": {},
                    }
                )
            )

            error = json.loads(await ws.receive_text())
            assert error["type"] == "error"
            assert error["recoverable"] is False
            assert "10 characters or fewer" in error["message"]
    finally:
        app.dependency_overrides.pop(get_settings, None)

    assert fake_orchestrator.run_calls == 0


async def test_invalid_filter_payload_rejected_before_search(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    fake_orchestrator: Any,
) -> None:
    _user, token = authenticated_user

    async with ws_connect(token) as ws:
        await ws.send_text(
            json.dumps(
                {
                    "type": "start_search",
                    "query": "draw cards",
                    "filters": {"maxCmc": -1},
                }
            )
        )

        error = json.loads(await ws.receive_text())
        assert error["type"] == "error"
        assert error["recoverable"] is False
        assert "expected start_search" in error["message"]

    assert fake_orchestrator.run_calls == 0


# ---------------------------------------------------------------------------
# Cancel
# ---------------------------------------------------------------------------


async def test_cancel_interrupts_mid_search(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    fake_orchestrator: Any,
) -> None:
    user, token = authenticated_user
    # finish_event is NOT set — orchestrator will wait for cancel

    async with ws_connect(token) as ws:
        await ws.send_text(_START_SEARCH)

        search_started = json.loads(await ws.receive_text())
        assert search_started["type"] == "search_started"

        await ws.send_text(_CANCEL)

        cancelled = json.loads(await ws.receive_text())
        assert cancelled["type"] == "cancelled"


# ---------------------------------------------------------------------------
# Reconnect
# ---------------------------------------------------------------------------


async def test_reconnect_sees_search_in_progress(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    fake_orchestrator: Any,
) -> None:
    user, token = authenticated_user

    # Connection A: start a search (orchestrator parked)
    async with ws_connect(token) as ws_a:
        await ws_a.send_text(_START_SEARCH)
        started = json.loads(await ws_a.receive_text())
        assert started["type"] == "search_started"

        # Connection B: reconnect while search is live
        async with ws_connect(token) as ws_b:
            in_progress = json.loads(await ws_b.receive_text())
            assert in_progress["type"] == "search_in_progress"
            assert in_progress["query"] == "draw cards"

        # Release connection A
        fake_orchestrator.finish_event.set()

        complete = json.loads(await ws_a.receive_text())
        assert complete["type"] == "search_complete"


async def test_reconnect_can_cancel(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    fake_orchestrator: Any,
) -> None:
    user, token = authenticated_user

    async with ws_connect(token) as ws_a:
        await ws_a.send_text(_START_SEARCH)
        started = json.loads(await ws_a.receive_text())
        assert started["type"] == "search_started"

        # Connection B: cancel via reconnect
        async with ws_connect(token) as ws_b:
            in_progress = json.loads(await ws_b.receive_text())
            assert in_progress["type"] == "search_in_progress"

            await ws_b.send_text(_CANCEL)
            # ws_b closes naturally after sending cancel

        # Connection A should receive cancelled
        cancelled = json.loads(await ws_a.receive_text())
        assert cancelled["type"] == "cancelled"


async def test_reconnect_rejects_start_search(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    fake_orchestrator: Any,
) -> None:
    user, token = authenticated_user

    async with ws_connect(token) as ws_a:
        await ws_a.send_text(_START_SEARCH)
        started = json.loads(await ws_a.receive_text())
        assert started["type"] == "search_started"

        async with ws_connect(token) as ws_b:
            in_progress = json.loads(await ws_b.receive_text())
            assert in_progress["type"] == "search_in_progress"

            # Attempt a second start_search — should be rejected
            await ws_b.send_text(_START_SEARCH)
            error = json.loads(await ws_b.receive_text())
            assert error["type"] == "error"
            assert error["recoverable"] is False
            assert "already in progress" in error["message"]

        fake_orchestrator.finish_event.set()

        complete = json.loads(await ws_a.receive_text())
        assert complete["type"] == "search_complete"


# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def _settings_with(**changes: Any) -> Iterator[None]:
    changed = get_settings().model_copy(update=changes)
    app.dependency_overrides[get_settings] = lambda: changed
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_settings, None)


@pytest_asyncio.fixture
async def separate_sessions_token(
    ws_setup: None, db_engine: AsyncEngine
) -> AsyncGenerator[str, None]:
    """A signed-in user, with a database session per socket that share a single connection."""
    engine = create_async_engine(db_engine.url, pool_size=1, max_overflow=0, pool_timeout=2)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def _get_db() -> AsyncGenerator[AsyncSession, None]:
        async with sessions() as session:
            yield session

    async with sessions() as db:
        user = User(google_sub=f"sub-{uuid4()}", email=f"{uuid4()}@example.com", name="Test")
        db.add(user)
        await db.flush()
        token = await _stored_refresh_token(db, user.id)
        await db.commit()

    app.dependency_overrides[get_db] = _get_db
    try:
        yield token
    finally:
        async with sessions() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()
        await engine.dispose()


async def test_sockets_opened_early_cannot_each_start_a_search(
    fake_orchestrator: Any, separate_sessions_token: str
) -> None:
    token = separate_sessions_token
    async with ws_connect(token) as ws_a, ws_connect(token) as ws_b:
        await asyncio.sleep(0.2)  # Let both sign in, so both are waiting to start
        await ws_a.send_text(_START_SEARCH)
        assert json.loads(await ws_a.receive_text())["type"] == "search_started"

        await ws_b.send_text(_START_SEARCH)
        assert json.loads(await ws_b.receive_text())["type"] == "search_in_progress"

        # The second socket is let go when the search ends, rather than kept open.
        fake_orchestrator.finish_event.set()
        assert json.loads(await ws_a.receive_text())["type"] == "search_complete"
        with pytest.raises(WebSocketDisconnect):
            async with asyncio.timeout(5):
                while True:
                    await ws_b.receive_text()
    assert fake_orchestrator.run_calls == 1


async def test_browser_that_stops_reading_does_not_hold_up_its_search(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    fake_orchestrator: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.ws.search._SEND_TIMEOUT_SECONDS", 0.05)
    _user, token = authenticated_user
    fake_orchestrator.finish_event.set()
    async with ws_connect(token) as ws:
        await ws.send_text(_START_SEARCH)  # and never read a reply
        async with asyncio.timeout(5):
            while not fake_orchestrator.run_calls or app.state.active_searches:
                await asyncio.sleep(0.01)


async def test_search_that_takes_too_long_is_stopped(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    fake_orchestrator: Any,
) -> None:
    _user, token = authenticated_user
    with _settings_with(search_max_seconds=0.05):
        async with ws_connect(token) as ws:
            await ws.send_text(_START_SEARCH)
            assert json.loads(await ws.receive_text())["type"] == "search_started"
            reply = await asyncio.wait_for(ws.receive_text(), 5)
            assert json.loads(reply)["type"] == "cancelled"


async def test_site_wide_limit_on_running_searches(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    fake_orchestrator: Any,
) -> None:
    _user, token = authenticated_user
    app.state.active_searches = {uuid4(): ActiveSearchEntry(query="someone else's")}
    with _settings_with(max_running_searches=1):
        async with ws_connect(token) as ws:
            await ws.send_text(_START_SEARCH)
            assert json.loads(await ws.receive_text())["message"] == SITE_BUSY
    assert fake_orchestrator.run_calls == 0


async def test_user_over_their_limit_is_refused_and_can_try_again_later(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    fake_orchestrator: Any,
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user
    db_session.add(SearchSession(user_id=user.id, query_text="q", filters={}, status="completed"))
    await db_session.flush()

    with _settings_with(searches_per_user_per_day=1):
        async with ws_connect(token) as ws:
            await ws.send_text(_START_SEARCH)
            error = json.loads(await ws.receive_text())
            assert error["type"] == "error"
            assert "searches" in error["message"]
    assert fake_orchestrator.run_calls == 0
    assert app.state.active_searches == {}


async def test_banned_user_closes_4401(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user
    user.banned_at = datetime.now(UTC)
    await db_session.flush()
    await _assert_ws_closes_4401(headers={**_ORIGIN_HEADERS, **_cookie_headers(token)})


async def test_silent_socket_is_closed(ws_setup: None, authenticated_user: tuple[Any, str]) -> None:
    _user, token = authenticated_user
    with _settings_with(ws_start_timeout_seconds=0.05):
        async with ws_connect(token) as ws:
            with pytest.raises(WebSocketDisconnect) as closed:
                await asyncio.wait_for(ws.receive_text(), 5)
    assert closed.value.code == 4408


async def test_waiting_sockets_hold_no_database_connection(
    fake_orchestrator: Any, separate_sessions_token: str
) -> None:
    """With a single database connection, one socket's search must work while others wait."""
    token = separate_sessions_token
    fake_orchestrator.finish_event.set()
    async with ws_connect(token), ws_connect(token), ws_connect(token) as ws:
        await ws.send_text(_START_SEARCH)
        reply = json.loads(await asyncio.wait_for(ws.receive_text(), 10))
        assert reply["type"] == "search_started"
