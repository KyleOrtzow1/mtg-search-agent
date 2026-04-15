import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from openai import AsyncOpenAI
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import InvalidTokenError, decode_access_token
from app.config import Settings, get_settings
from app.dependencies import get_db, get_openai_client
from app.models import User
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

_client_message_adapter: TypeAdapter[ClientMessage] = TypeAdapter(ClientMessage)


@dataclass
class ActiveSearchEntry:
    task: "asyncio.Task[list[CardResult]]"
    cancel_event: asyncio.Event
    query: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _authenticate(
    websocket: WebSocket,
    db: AsyncSession,
    settings: Settings,
) -> User | None:
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=_CLOSE_UNAUTHORIZED)
        return None
    try:
        user_id = decode_access_token(token, settings)
    except InvalidTokenError:
        await websocket.close(code=_CLOSE_UNAUTHORIZED)
        return None
    user = await db.scalar(select(User).where(User.id == user_id))
    if user is None:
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
    reject_start: bool,
    emit: "Emitter",
) -> None:
    """Read inbound messages until disconnect, cancel, or task completion.

    - cancel → set cancel_event and return
    - start_search (when reject_start=True) → emit error, keep listening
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
            if isinstance(msg, StartSearchMessage) and reject_start:
                await emit(ErrorMessage(message="search already in progress", recoverable=False))
    except asyncio.CancelledError:
        raise


async def _handle_reconnect_loop(
    websocket: WebSocket,
    entry: ActiveSearchEntry,
    emit: "Emitter",
) -> None:
    """Handle messages from a reconnected client while the original search runs.

    cancel → set entry.cancel_event and return
    start_search → reject with error
    disconnect → return (original orch_task keeps running)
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
                entry.cancel_event.set()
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
    await websocket.accept()

    user = await _authenticate(websocket, db, settings)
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
    existing = registry.get(user.id)
    if existing is not None:
        await emit(SearchInProgressMessage(query=existing.query))
        await _handle_reconnect_loop(websocket, existing, emit)
        with suppress(Exception):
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
        await emit(ErrorMessage(message="expected start_search", recoverable=False))
        with suppress(Exception):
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

    listen_task = asyncio.create_task(
        _listen_for_messages(websocket, cancel_event, reject_start=True, emit=emit)
    )
    try:
        await orch_task  # always drain to completion (even after disconnect)
    except Exception:
        logger.exception("Unexpected exception escaping SearchOrchestrator for user %s", user.id)
    finally:
        listen_task.cancel()
        with suppress(asyncio.CancelledError):
            await listen_task
        registry.pop(user.id, None)
        with suppress(Exception):
            await websocket.close()
