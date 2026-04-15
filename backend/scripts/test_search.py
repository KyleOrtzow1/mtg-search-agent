"""Quick smoke-test for the search pipeline against real OpenAI + Scryfall.

Usage:
    uv run python scripts/test_search.py "draw spells for commander"
    uv run python scripts/test_search.py "cheap removal for mono black"

Requires OPENAI_API_KEY in .env (or environment).
Does NOT require Postgres — the DB session is stubbed out.
Press Ctrl+C to cancel mid-search.
"""

import asyncio
import contextlib
import json
import os
import sys
from pathlib import Path

# Force UTF-8 output so block/box characters render correctly on Windows,
# including when stdout is redirected to a file.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx

# Allow running from both `backend/` and the repo root.
_backend_dir = Path(__file__).resolve().parent.parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

# Load .env from the repo root (parent of backend/) so OPENAI_API_KEY etc. are available.
# pydantic-settings resolves ".env" relative to CWD, which may not be the repo root.
_env_file = _backend_dir.parent / ".env"
if _env_file.exists():
    from dotenv import load_dotenv

    load_dotenv(_env_file, override=False)

# JWT_SECRET validator requires a value — set a dummy so Settings() doesn't
# blow up when the user only has OPENAI_API_KEY in their .env.
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-thirty-two-bytes!!")

from app.config import get_settings  # noqa: E402
from app.schemas.filters import FilterState  # noqa: E402
from app.schemas.websocket import ServerMessage  # noqa: E402
from app.scryfall.client import ScryfallClient  # noqa: E402
from app.scryfall.tag_search import load_tags  # noqa: E402
from app.search.orchestrator import SearchOrchestrator  # noqa: E402
from openai import AsyncOpenAI  # noqa: E402

_TAGS_FILE = _backend_dir / "data" / "tags.json"


def _stub_db() -> MagicMock:
    """No-op AsyncSession stub — avoids needing a live Postgres connection."""
    stub = MagicMock()
    stub.add = MagicMock()
    stub.commit = AsyncMock()
    return stub


async def _emit(msg: ServerMessage) -> None:
    data = msg.model_dump()
    msg_type = data.pop("type")

    # Suppress noisy per-card batch data — just show the count.
    if msg_type == "evaluation_batch":
        n = len(data.get("results", []))
        print(f"\n[{msg_type}] evaluated {n} cards")
        return

    if msg_type == "evaluation_progress":
        done = data["cards_evaluated"]
        total = data["total_cards"]
        bar = "█" * int(20 * done / total) + "░" * (20 - int(20 * done / total))
        print(f"\r[{msg_type}] {bar} {done}/{total}", end="", flush=True)
        if done == total:
            print()
        return

    print(f"\n[{msg_type}]", json.dumps(data, indent=2, default=str))


async def run(query: str) -> None:
    settings = get_settings()

    if not settings.openai_api_key:
        print("ERROR: OPENAI_API_KEY is not set in your .env file.")
        sys.exit(1)

    print(f"\nQuery      : {query!r}")
    print(f"Generator  : {settings.query_generator_model}")
    print(f"Evaluator  : {settings.evaluation_model}")
    print(f"Max loops  : {settings.max_search_loops}")
    print(f"Top cards  : {settings.top_cards_to_display}")
    print()

    cancel_event = asyncio.Event()

    def _on_sigint() -> None:
        print("\n\nCancelling search…")
        cancel_event.set()

    loop = asyncio.get_running_loop()
    import signal

    with contextlib.suppress(NotImplementedError):
        loop.add_signal_handler(signal.SIGINT, _on_sigint)

    async with httpx.AsyncClient(timeout=30.0) as http_client:
        scryfall = ScryfallClient(http_client)
        tags = await load_tags(http_client, _TAGS_FILE)
        print(f"Loaded {len(tags)} Scryfall oracle tags.\n")

        orch = SearchOrchestrator(
            scryfall_client=scryfall,
            openai_client=AsyncOpenAI(api_key=settings.openai_api_key),
            db=_stub_db(),
            user_id=uuid4(),
            cancel_event=cancel_event,
            event_callback=_emit,
            tags=tags,
            settings=settings,
        )

        try:
            top_cards = await orch.run(query, FilterState())
        except KeyboardInterrupt:
            cancel_event.set()
            top_cards = []

    print("\n" + "═" * 64)
    if top_cards:
        print(f"  TOP {len(top_cards)} RESULTS")
        print("═" * 64)
        for i, card in enumerate(top_cards, 1):
            print(f"  {i:2}. [{card.power_score}/10]  {card.name}")
            print(f"       {card.type_line}")
            print(f"       {card.reasoning}")
            print()
    else:
        print("  No relevant cards found.")
    print("═" * 64)


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "ramp spells for commander"
    asyncio.run(run(query))
