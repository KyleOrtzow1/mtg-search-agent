from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from openai import AsyncOpenAI

from app.api.history import router as history_router
from app.api.preferences import router as preferences_router
from app.api.usage import router as usage_router
from app.auth.router import router as auth_router
from app.config import get_settings
from app.db import dispose_engine, get_engine
from app.scryfall.client import ScryfallClient
from app.scryfall.tag_search import load_tags
from app.ws.search import router as ws_router

_TAGS_FILE = Path(__file__).parent.parent / "data" / "tags.json"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    get_engine()
    app.state.active_searches = {}

    async with (
        httpx.AsyncClient(timeout=30.0) as http_client,
        AsyncOpenAI(api_key=settings.openai_api_key) as openai_client,
    ):
        app.state.openai = openai_client
        app.state.scryfall = ScryfallClient(http_client)
        app.state.tags = await load_tags(http_client, _TAGS_FILE)
        try:
            yield
        finally:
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
