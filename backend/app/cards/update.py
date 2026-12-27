"""Bring the saved cards up to date with Scryfall's bulk files.

This runs as its own process, `python -m app.cards.update`. Python keeps much of the memory an
update needs, and only gives all of it back when the process ends. Embeddings are kept between
updates, so only new or reworded cards are paid for.
"""

import asyncio
import logging
import subprocess
import sys
from pathlib import Path

import httpx
import numpy as np

from app.cards.embeddings import embed
from app.cards.files import CardRecord, read_card_file, read_tag_file
from app.cards.index import embedding_text
from app.cards.saved import SavedCards
from app.config import Settings
from app.search.model_api import ModelAPIError

logger = logging.getLogger(__name__)

_BULK_URL = "https://api.scryfall.com/bulk-data"
_HEADERS = {"User-Agent": "mtg-search-agent/1.0", "Accept": "application/json"}
_RETRY_VECTORS = "--retry-vectors"
_CHANGED = "changed"


class CardUpdateError(Exception):
    """The update process failed. Its own error is in the log."""


async def update_in_own_process(settings: Settings, retry_vectors: bool) -> bool:
    """Run `update_saved_cards` in a new process, which is stopped if this is cancelled."""
    command = [sys.executable, "-m", "app.cards.update", *([_RETRY_VECTORS] * retry_vectors)]
    # asyncio's own subprocesses don't work under `uvicorn --reload` on Windows.
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        output, _ = await asyncio.to_thread(
            process.communicate, settings.model_dump_json().encode()
        )
    finally:
        if process.poll() is None:
            process.kill()
    if process.returncode:
        raise CardUpdateError(f"The card update stopped with exit code {process.returncode}")
    return output.decode().strip() == _CHANGED


async def update_saved_cards(
    http: httpx.AsyncClient, settings: Settings, retry_vectors: bool
) -> bool:
    """Download the cards if Scryfall has newer files. Returns whether there is more to load.

    `retry_vectors` tries to embed cards that have no vector yet, even if nothing is newer.
    """
    saved = SavedCards(settings)
    response = await http.get(_BULK_URL, headers=_HEADERS)
    response.raise_for_status()
    files = {item["type"]: item for item in response.json()["data"]}
    cards, tags = files["oracle_cards"], files["oracle_tags"]
    version = f"{cards['updated_at']} {tags['updated_at']}"
    is_newer = version != saved.version
    if not is_newer and not retry_vectors:
        return False

    if is_newer:
        saved.mark_incomplete()
        await _download(http, cards["jsonl_download_uri"], saved.cards_file)
        await _download(http, tags["jsonl_download_uri"], saved.tags_file)
        # The server drops its current cards before it loads these, so check they can be read.
        read_tag_file(saved.tags_file)
    records = read_card_file(saved.cards_file)
    if not records:
        raise ValueError("Scryfall's card file has no cards we can use")
    has_vectors = await _add_vectors(saved, records, http, settings)
    if is_newer:
        saved.mark_complete(version)
    return is_newer or has_vectors


async def _download(http: httpx.AsyncClient, url: str, target: Path) -> None:
    temporary = target.with_suffix(".download")
    async with http.stream("GET", url, headers=_HEADERS, timeout=120.0) as response:
        response.raise_for_status()
        with temporary.open("wb") as out:
            async for chunk in response.aiter_raw():
                out.write(chunk)
    temporary.replace(target)


async def _add_vectors(
    saved: SavedCards, records: list[CardRecord], http: httpx.AsyncClient, settings: Settings
) -> bool:
    """Embed the cards that have no saved vector. Returns whether every card has one now."""
    keys = saved.vector_keys(records)
    known = saved.read_vectors()
    missing = [i for i, key in enumerate(keys) if key not in known]
    if not missing:
        return True
    if not settings.decision_api_key:
        logger.warning("No DECISION_API_KEY, so cards can't be searched by meaning")
        return False
    logger.info("Embedding %d cards", len(missing))
    try:
        fresh = await embed([embedding_text(records[i].card) for i in missing], http, settings)
    except ModelAPIError as exc:
        logger.warning("Could not embed cards, so searching without meaning: %s", exc)
        return False
    known |= {keys[i]: row for i, row in zip(missing, fresh, strict=True)}
    saved.write_vectors(keys, np.stack([known[key] for key in keys]))
    return True


async def _main() -> None:
    settings = Settings.model_validate_json(sys.stdin.buffer.read())
    async with httpx.AsyncClient(timeout=30.0) as http:
        if await update_saved_cards(http, settings, _RETRY_VECTORS in sys.argv):
            print(_CHANGED)


if __name__ == "__main__":
    asyncio.run(_main())
