import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from openai import AsyncOpenAI
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import InvalidTokenError, decode_refresh_token, hash_token_id
from app.auth.router import REFRESH_COOKIE_NAME
from app.config import Settings, get_settings
from app.dependencies import get_db, get_openai_client
from app.models import RefreshToken, User
from app.schemas.card import CardResult
from app.schemas.websocket import (
    CancelMessage,
    ClientMessage,
    ErrorMessage,
    SearchInProgressMessage,
    ServerMessage,
    StartSearchMessage,
)
from app.scryfall.client import ScryfallClient
from app.search.orchestrator import SearchOrchestrator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws", tags=["ws"])

_CLOSE_UNAUTHORIZED = 4401
_CLOSE_FORBIDDEN = 4403

_client_message_adapter: TypeAdapter[ClientMessage] = TypeAdapter(ClientMessage)


@dataclass
class ActiveSearchEntry:
    task: "asyncio.Task[list[CardResult]]"
    cancel_event: asyncio.Event
    query: str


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
    if user is None:
        await websocket.close(code=_CLOSE_UNAUTHORIZED)
        return None
    return user


def _parse_client_message(raw: str) -> ClientMessage | None:
    try:
        return _client_message_adapter.validate_json(raw)
    except (ValidationError, ValueError):
        return None


def _query_length_error(query: str, max_length: int) -> ErrorMessage | None:
    if len(query) <= max_length:
        return None
    return ErrorMessage(
        message=f"search query must be {max_length} characters or fewer",
        recoverable=False,
    )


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


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

type Emitter = Callable[[ServerMessage], Awaitable[None]]


@router.websocket("/search")
async def search_ws(
    websocket: WebSocket,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    openai_client: Annotated[AsyncOpenAI, Depends(get_openai_client)],
) -> None:
    if not await _validate_origin(websocket, settings):
        return
    await websocket.accept()

    try:
        user = await _authenticate(websocket, db, settings)
    except Exception:
        logger.exception("WS unexpected error during authentication")
        return
    if user is None:
        return

    registry: dict[UUID, ActiveSearchEntry] = websocket.app.state.active_searches
    scryfall: ScryfallClient = websocket.app.state.scryfall
    tags: list[str] = websocket.app.state.tags

    async def emit(msg: ServerMessage) -> None:
        with suppress(WebSocketDisconnect, RuntimeError):
            await websocket.send_text(msg.model_dump_json())

    # ------------------------------------------------------------------
    # Branch A: reconnect while a search is already live for this user
    # ------------------------------------------------------------------
    # Single-process, single-worker assumption: the async gap between _authenticate (which
    # yields to the event loop for the DB lookup) and this registry.get() is non-zero but
    # negligible. Two simultaneous connections for the same user could both pass this check
    # before either writes back, orphaning an orchestrator task. A multi-worker deployment
    # would need a distributed lock here.
    existing = registry.get(user.id)
    if existing is not None:
        await emit(SearchInProgressMessage(query=existing.query))
        await _listen_for_messages(websocket, existing.cancel_event, emit=emit)
        with suppress(WebSocketDisconnect, RuntimeError):
            await websocket.close()
        return

    # ------------------------------------------------------------------
    # Branch B: new connection — wait for start_search
    # ------------------------------------------------------------------
    try:
        raw = await websocket.receive_text()
    except WebSocketDisconnect:
        return

    msg = _parse_client_message(raw)
    if not isinstance(msg, StartSearchMessage):
        msg_type = getattr(msg, "type", None)
        logger.warning("WS unexpected first message type=%s for user=%s", msg_type, user.id)
        await emit(ErrorMessage(message="expected start_search", recoverable=False))
        with suppress(WebSocketDisconnect, RuntimeError):
            await websocket.close()
        return

    if query_error := _query_length_error(msg.query, settings.search_query_max_length):
        await emit(query_error)
        with suppress(WebSocketDisconnect, RuntimeError):
            await websocket.close()
        return

    cancel_event = asyncio.Event()
    orchestrator = SearchOrchestrator(
        scryfall_client=scryfall,
        openai_client=openai_client,
        db=db,
        user_id=user.id,
        cancel_event=cancel_event,
        event_callback=emit,
        tags=tags,
        settings=settings,
    )

    orch_task: asyncio.Task[list[CardResult]] = asyncio.create_task(
        orchestrator.run(msg.query, msg.filters)
    )
    registry[user.id] = ActiveSearchEntry(
        task=orch_task,
        cancel_event=cancel_event,
        query=msg.query,
    )

    listen_task = asyncio.create_task(_listen_for_messages(websocket, cancel_event, emit=emit))
    try:
        await orch_task  # always drain to completion (even after disconnect)
    except Exception:
        logger.exception("Unexpected exception escaping SearchOrchestrator for user %s", user.id)
    finally:
        listen_task.cancel()
        with suppress(asyncio.CancelledError):
            await listen_task
        registry.pop(user.id, None)
        with suppress(WebSocketDisconnect, RuntimeError):
            await websocket.close()
