import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access import access_refusal
from app.auth.jwt import InvalidTokenError, decode_refresh_token, hash_token_id
from app.auth.router import REFRESH_COOKIE_NAME
from app.config import Settings, get_settings
from app.dependencies import get_db
from app.models import RefreshToken, User
from app.schemas.websocket import (
    CancelMessage,
    ClientMessage,
    ErrorMessage,
    SearchInProgressMessage,
    ServerMessage,
    StartSearchMessage,
)
from app.search.limits import SITE_BUSY, search_refusal
from app.search.orchestrator import SearchOrchestrator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws", tags=["ws"])

_CLOSE_UNAUTHORIZED = 4401
_CLOSE_FORBIDDEN = 4403
_CLOSE_TIMEOUT = 4408

# How long to wait for a browser that has stopped reading
_SEND_TIMEOUT_SECONDS = 10.0

_SEARCH_FAILED = "Search failed due to an internal error. Please try again."

_client_message_adapter: TypeAdapter[ClientMessage] = TypeAdapter(ClientMessage)


@dataclass
class ActiveSearchEntry:
    query: str
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    finished: asyncio.Event = field(default_factory=asyncio.Event)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _validate_origin(websocket: WebSocket, settings: Settings) -> bool:
    origin = websocket.headers.get("origin")
    if origin not in settings.cors_allow_origins:
        await websocket.close(code=_CLOSE_FORBIDDEN)
        return False
    return True


async def _authenticate(
    websocket: WebSocket,
    db: AsyncSession,
    settings: Settings,
) -> User | None:
    token = websocket.cookies.get(REFRESH_COOKIE_NAME)
    if not token:
        await websocket.close(code=_CLOSE_UNAUTHORIZED)
        return None
    try:
        claims = decode_refresh_token(token, settings)
    except InvalidTokenError:
        await websocket.close(code=_CLOSE_UNAUTHORIZED)
        return None
    token_hash = hash_token_id(claims.jti)
    stored_token_id = await db.scalar(
        select(RefreshToken.id).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.user_id == claims.user_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > datetime.now(UTC),
        )
    )
    if stored_token_id is None:
        await websocket.close(code=_CLOSE_UNAUTHORIZED)
        return None

    user = await db.scalar(select(User).where(User.id == claims.user_id))
    if user is None or access_refusal(user.email, user, settings):
        await websocket.close(code=_CLOSE_UNAUTHORIZED)
        return None
    return user


def _parse_client_message(raw: str) -> ClientMessage | None:
    try:
        return _client_message_adapter.validate_json(raw)
    except (ValidationError, ValueError):
        return None


async def _listen_for_messages(
    websocket: WebSocket,
    cancel_event: asyncio.Event,
    *,
    emit: "Emitter",
) -> None:
    """Read inbound messages until disconnect, cancel, or task completion.

    - cancel → set cancel_event and return
    - start_search → emit error, keep listening
    - malformed / unknown → ignore
    - WebSocketDisconnect → return without signalling cancel (orchestrator keeps running)
    """
    try:
        while True:
            try:
                raw = await websocket.receive_text()
            except WebSocketDisconnect:
                return
            msg = _parse_client_message(raw)
            if msg is None:
                continue
            if isinstance(msg, CancelMessage):
                cancel_event.set()
                return
            if isinstance(msg, StartSearchMessage):
                await emit(ErrorMessage(message="search already in progress", recoverable=False))
    except asyncio.CancelledError:
        raise


async def _join_running_search(
    websocket: WebSocket, running: ActiveSearchEntry, *, emit: "Emitter"
) -> None:
    """Let another connection of the same user cancel their search, until it ends."""
    await emit(SearchInProgressMessage(query=running.query))
    waits = [
        asyncio.create_task(_listen_for_messages(websocket, running.cancel_event, emit=emit)),
        asyncio.create_task(running.finished.wait()),
    ]
    try:
        await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in waits:
            task.cancel()


async def _refuse(message: str, *, emit: "Emitter", websocket: WebSocket) -> None:
    await emit(ErrorMessage(message=message, recoverable=False))
    await _close(websocket)


async def _close(websocket: WebSocket, code: int = 1000) -> None:
    with suppress(WebSocketDisconnect, RuntimeError):
        await websocket.close(code=code)


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

type Emitter = Callable[[ServerMessage], Awaitable[None]]


@router.websocket("/search")
async def search_ws(
    websocket: WebSocket,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    if not await _validate_origin(websocket, settings):
        return
    await websocket.accept()

    try:
        user = await _authenticate(websocket, db, settings)
        # Hand the database connection back. This socket may now wait on the browser, and a few
        # idle sockets would otherwise hold every connection the site has.
        await db.commit()
    except Exception:
        logger.exception("WS unexpected error during authentication")
        return
    if user is None:
        return

    registry: dict[UUID, ActiveSearchEntry] = websocket.app.state.active_searches

    is_reachable = True

    async def emit(msg: ServerMessage) -> None:
        # Searches wait for their messages to be sent, so a browser that never reads them would
        # keep its search, and the site's limited search slots, busy forever.
        nonlocal is_reachable
        if not is_reachable:
            return
        try:
            async with asyncio.timeout(_SEND_TIMEOUT_SECONDS):
                await websocket.send_text(msg.model_dump_json())
        except (WebSocketDisconnect, RuntimeError, TimeoutError):
            is_reachable = False

    if running := registry.get(user.id):
        await _join_running_search(websocket, running, emit=emit)
        await _close(websocket)
        return

    try:
        async with asyncio.timeout(settings.ws_start_timeout_seconds):
            raw = await websocket.receive_text()
    except WebSocketDisconnect:
        return
    except TimeoutError:
        await _close(websocket, _CLOSE_TIMEOUT)
        return

    msg = _parse_client_message(raw)
    if not isinstance(msg, StartSearchMessage):
        msg_type = getattr(msg, "type", None)
        logger.warning("WS unexpected first message type=%s for user=%s", msg_type, user.id)
        await _refuse("expected start_search", emit=emit, websocket=websocket)
        return

    if len(msg.query) > settings.search_query_max_length:
        await _refuse(
            f"search query must be {settings.search_query_max_length} characters or fewer",
            emit=emit,
            websocket=websocket,
        )
        return

    # Look again, because another connection may have started a search while this one waited.
    # Nothing may be awaited between here and adding the entry, or two could both start.
    if running := registry.get(user.id):
        await _join_running_search(websocket, running, emit=emit)
        await _close(websocket)
        return
    if len(registry) >= settings.max_running_searches:
        await _refuse(SITE_BUSY, emit=emit, websocket=websocket)
        return
    entry = registry[user.id] = ActiveSearchEntry(query=msg.query)
    deadline = asyncio.get_running_loop().call_later(
        settings.search_max_seconds, entry.cancel_event.set
    )

    listen_task: asyncio.Task[None] | None = None
    try:
        if refusal := await search_refusal(db, user, list(registry), settings):
            await emit(ErrorMessage(message=refusal, recoverable=False))
            return
        orchestrator = SearchOrchestrator(
            card_store=websocket.app.state.card_store,
            http_client=websocket.app.state.http,
            db=db,
            user_id=user.id,
            cancel_event=entry.cancel_event,
            event_callback=emit,
            settings=settings,
        )
        listen_task = asyncio.create_task(
            _listen_for_messages(websocket, entry.cancel_event, emit=emit)
        )
        # Runs to the end even if the browser disconnects, so the search is in their history.
        await orchestrator.run(msg.query, msg.filters)
    except Exception:
        logger.exception("Could not run a search for user %s", user.id)
        await emit(ErrorMessage(message=_SEARCH_FAILED, recoverable=False))
    finally:
        deadline.cancel()
        registry.pop(user.id, None)
        entry.finished.set()
        if listen_task is not None:
            listen_task.cancel()
            with suppress(asyncio.CancelledError):
                await listen_task
        await _close(websocket)
