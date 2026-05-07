"""
Fixtures for WebSocket integration tests.

Fixture hierarchy (in addition to session-scoped fixtures in tests/conftest.py):
  authenticated_user  (function) — inserts a User row, returns (user, refresh_token)
  fake_orchestrator   (function) — patches SearchOrchestrator with a controllable fake
  ws_setup            (function) — sets up app.state stubs + dependency override

Module-level helper:
  ws_connect(token)   — asynccontextmanager that creates a fresh cookie-authenticated client
                        (and its anyio cancel scope) inside the calling task, so
                        teardown never crosses task boundaries.
"""

# ruff: noqa: E402 -- JWT_SECRET must be set before app.* imports
import os

os.environ.setdefault("JWT_SECRET", "test-jwt-secret-thirty-two-bytes!!")

import asyncio
import contextlib
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock, patch
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from app.auth.jwt import create_refresh_token, hash_token_id
from app.auth.router import REFRESH_COOKIE_NAME
from app.config import get_settings
from app.dependencies import get_db
from app.main import app
from app.models import RefreshToken, User
from app.schemas.websocket import (
    CancelledMessage,
    SearchCompleteMessage,
    SearchStartedMessage,
)
from app.scryfall.client import ScryfallClient
from httpx_ws import aconnect_ws
from httpx_ws.transport import ASGIWebSocketTransport
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

# ---------------------------------------------------------------------------
# Module-level connection helper
# ---------------------------------------------------------------------------


@contextlib.asynccontextmanager
async def ws_connect(
    token: str,
    path: str = "/ws/search",
    *,
    origin: str = "http://localhost:3000",
):
    """Open a WebSocket to the test app.

    Creates a fresh httpx.AsyncClient (and the anyio cancel scope inside it)
    within the calling asyncio task, so teardown never crosses task boundaries.
    """
    async with (
        httpx.AsyncClient(
            transport=ASGIWebSocketTransport(app=app),
            base_url="http://test",
        ) as client,
        aconnect_ws(
            path, client, headers={"Origin": origin, "Cookie": f"{REFRESH_COOKIE_NAME}={token}"}
        ) as ws,
    ):
        yield ws


# ---------------------------------------------------------------------------
# Fake orchestrator
# ---------------------------------------------------------------------------


@dataclass
class FakeOrchestratorHandle:
    """Yielded to tests so they can control the fake orchestrator."""

    finish_event: asyncio.Event = field(default_factory=asyncio.Event)
    cancel_event: asyncio.Event | None = None  # set by the WS handler before run()
    run_calls: int = 0


class FakeOrchestrator:
    """Drop-in replacement for SearchOrchestrator.

    - Emits SearchStartedMessage immediately.
    - Awaits finish_event or cancel_event, whichever fires first.
    - On cancel: emits CancelledMessage, returns [].
    - On finish: emits SearchCompleteMessage, returns [].
    """

    def __init__(self, handle: FakeOrchestratorHandle, **kwargs: Any) -> None:
        self._handle = handle
        self._emit = kwargs["event_callback"]
        cancel_ev: asyncio.Event = kwargs["cancel_event"]
        handle.cancel_event = cancel_ev

    async def run(self, user_query: str, filters: Any) -> list[Any]:
        self._handle.run_calls += 1
        await self._emit(SearchStartedMessage(max_loops=1))

        finish = self._handle.finish_event
        cancel = self._handle.cancel_event
        assert cancel is not None

        finish_task = asyncio.create_task(finish.wait())
        cancel_task = asyncio.create_task(cancel.wait())
        _done, pending = await asyncio.wait(
            {finish_task, cancel_task}, return_when=asyncio.FIRST_COMPLETED
        )
        for t in pending:
            t.cancel()

        if cancel.is_set():
            await self._emit(CancelledMessage())
            return []

        await self._emit(SearchCompleteMessage(top_cards=[], total_loops=1))
        return []


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_orchestrator() -> Any:
    """Patch SearchOrchestrator with FakeOrchestrator; yield the control handle."""
    handle = FakeOrchestratorHandle()

    def _factory(**kwargs: Any) -> FakeOrchestrator:
        return FakeOrchestrator(handle, **kwargs)

    with patch("app.ws.search.SearchOrchestrator", side_effect=_factory):
        yield handle


@pytest_asyncio.fixture
async def authenticated_user(db_session: AsyncSession) -> tuple[User, str]:
    """Insert a User row and return (user, refresh_token)."""
    user = User(
        google_sub=f"sub-{uuid4()}",
        email=f"test-{uuid4()}@example.com",
        name="Test User",
    )
    db_session.add(user)
    await db_session.flush()
    await db_session.refresh(user)

    settings = get_settings()
    token, jti = create_refresh_token(user.id, settings)
    db_session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token_id(jti),
            expires_at=datetime.now(UTC) + timedelta(days=settings.jwt_refresh_token_expire_days),
        )
    )
    await db_session.flush()
    return user, token


@pytest_asyncio.fixture
async def ws_setup(db_session: AsyncSession) -> AsyncGenerator[None, None]:
    """Stub app.state and override get_db — no httpx.AsyncClient here."""

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.state.active_searches = {}
    app.state.openai = MagicMock(spec=AsyncOpenAI)
    app.state.scryfall = MagicMock(spec=ScryfallClient)
    app.state.tags = []
    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.state.active_searches = {}
        app.state.openai = MagicMock(spec=AsyncOpenAI)
        app.state.scryfall = MagicMock(spec=ScryfallClient)
        app.state.tags = []
