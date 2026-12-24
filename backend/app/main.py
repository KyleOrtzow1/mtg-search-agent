import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.history import router as history_router
from app.api.preferences import router as preferences_router
from app.api.usage import router as usage_router
from app.auth.router import router as auth_router
from app.cards.store import CardStore
from app.config import get_settings
from app.db import dispose_engine, get_engine
from app.ws.search import router as ws_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    get_engine()
    app.state.active_searches = {}

    if not settings.decision_api_key:
        logger.warning("DECISION_API_KEY is not set, so searches will fail")

    async with httpx.AsyncClient(timeout=30.0) as http_client:
        app.state.http = http_client
        app.state.card_store = CardStore(http_client, settings)
        card_refresh = asyncio.create_task(app.state.card_store.run())
        try:
            yield
        finally:
            card_refresh.cancel()
            with suppress(asyncio.CancelledError):
                await card_refresh
            await dispose_engine()


app = FastAPI(title="MTG Search Agent", lifespan=lifespan)

_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.cors_allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(ws_router)
app.include_router(history_router)
app.include_router(preferences_router)
app.include_router(usage_router)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
