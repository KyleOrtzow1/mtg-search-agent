"""
Integration tests for the /ws/search WebSocket endpoint.

All tests use FakeOrchestrator (via the fake_orchestrator fixture) so no real
OpenAI or Scryfall calls are made. The real Postgres container is used for
user/session persistence.
"""

import json
from typing import Any
from uuid import uuid4

import httpx
import pytest
from app.auth.jwt import create_access_token, create_refresh_token
from app.auth.router import REFRESH_COOKIE_NAME
from app.config import get_settings
from app.main import app
from httpx_ws import aconnect_ws
from httpx_ws.transport import ASGIWebSocketTransport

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


# ---------------------------------------------------------------------------
# Auth tests
# ---------------------------------------------------------------------------


_TRUSTED_ORIGIN = "http://localhost:3000"
_ORIGIN_HEADERS = {"Origin": _TRUSTED_ORIGIN}


async def test_missing_token_closes_4401(ws_setup: None) -> None:
    with pytest.raises(Exception):  # noqa: B017
        async with httpx.AsyncClient(
            transport=ASGIWebSocketTransport(app=app),
            base_url="http://test",
        ) as client:
            async with aconnect_ws(_WS_PATH, client, headers=_ORIGIN_HEADERS) as ws:
                await ws.receive_text()


async def test_invalid_token_closes_4401(ws_setup: None) -> None:
    with pytest.raises(Exception):  # noqa: B017
        async with httpx.AsyncClient(
            transport=ASGIWebSocketTransport(app=app),
            base_url="http://test",
        ) as client:
            async with aconnect_ws(
                _WS_PATH,
                client,
                headers={**_ORIGIN_HEADERS, **_cookie_headers("garbage.token.value")},
            ) as ws:
                await ws.receive_text()


async def test_query_token_without_cookie_closes_4401(
    ws_setup: None,
    authenticated_user: tuple[Any, str],
) -> None:
    user, _refresh_token = authenticated_user
    settings = get_settings()
    access_token = create_access_token(user.id, settings)

    with pytest.raises(Exception):  # noqa: B017
        async with httpx.AsyncClient(
            transport=ASGIWebSocketTransport(app=app),
            base_url="http://test",
        ) as client:
            async with aconnect_ws(
                f"{_WS_PATH}?token={access_token}", client, headers=_ORIGIN_HEADERS
            ) as ws:
                await ws.receive_text()


async def test_unknown_user_closes_4401(ws_setup: None) -> None:
    """Valid JWT but for a user_id that doesn't exist in the DB."""
    settings = get_settings()
    token, _jti = create_refresh_token(uuid4(), settings)

    with pytest.raises(Exception):  # noqa: B017
        async with httpx.AsyncClient(
            transport=ASGIWebSocketTransport(app=app),
            base_url="http://test",
        ) as client:
            async with aconnect_ws(
                _WS_PATH, client, headers={**_ORIGIN_HEADERS, **_cookie_headers(token)}
            ) as ws:
                await ws.receive_text()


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
