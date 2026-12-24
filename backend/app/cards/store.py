"""Keep our own copy of the cards on disk and in memory, and refresh it daily.

Scryfall's bulk files are the source. Embeddings are kept between refreshes, so only new or
reworded cards are paid for.
"""

import asyncio
import hashlib
import json
import logging
import zipfile
from pathlib import Path

import httpx
import numpy as np

from app.cards.embeddings import embed
from app.cards.files import CardRecord, TagRecord, read_card_file, read_tag_file
from app.cards.index import CardIndex, Vector, embedding_text
from app.config import Settings
from app.search.model_api import ModelAPIError

logger = logging.getLogger(__name__)

_BULK_URL = "https://api.scryfall.com/bulk-data"
_HEADERS = {"User-Agent": "mtg-search-agent/1.0", "Accept": "application/json"}
_RETRY_SECONDS = 15 * 60


class CardsUnavailableError(Exception):
    """There is no copy of the cards to search yet."""


class CardStore:
    def __init__(self, http_client: httpx.AsyncClient, settings: Settings) -> None:
        self._http = http_client
        self._settings = settings
        self._folder = Path(settings.card_data_dir)
        self._index: CardIndex | None = None
        self._version = ""
        self._first_attempt_done = asyncio.Event()

    async def get(self) -> CardIndex:
        """Return the index, waiting for the first download if it is still running."""
        if self._index is None:
            try:
                async with asyncio.timeout(self._settings.card_data_wait_seconds):
                    await self._first_attempt_done.wait()
            except TimeoutError as exc:
                raise CardsUnavailableError from exc
        if self._index is None:
            raise CardsUnavailableError
        return self._index

    async def run(self) -> None:
        """Load the saved copy, then keep it fresh until cancelled."""
        try:
            await self.load_saved()
        except Exception:
            logger.exception("Could not load the saved cards; downloading them again")

        while True:
            delay = self._settings.card_refresh_hours * 3600
            try:
                await self.refresh()
                if self._settings.decision_api_key and self._index and self._index.vectors is None:
                    delay = min(delay, _RETRY_SECONDS)
            except Exception:
                logger.exception("Card refresh failed; keeping the current copy")
                delay = min(delay, _RETRY_SECONDS)
            self._first_attempt_done.set()
            await asyncio.sleep(delay)

    @property
    def _cards_file(self) -> Path:
        return self._folder / "cards.jsonl.gz"

    @property
    def _tags_file(self) -> Path:
        return self._folder / "tags.jsonl.gz"

    @property
    def _version_file(self) -> Path:
        return self._folder / "version.txt"

    @property
    def _vectors_file(self) -> Path:
        return self._folder / "vectors.npz"

    async def load_saved(self) -> None:
        """Use the copy on disk, if there is a complete one."""
        if not self._version_file.exists():
            return
        version = self._version_file.read_text(encoding="utf-8")
        records, tags = await asyncio.to_thread(self._read_saved)
        await self._use(records, tags)
        self._version = version

    def _read_saved(self) -> tuple[list[CardRecord], list[TagRecord]]:
        # These are Scryfall's own files, so changing how we read them needs no new download.
        return read_card_file(self._cards_file), read_tag_file(self._tags_file)

    async def refresh(self) -> bool:
        """Download the cards if Scryfall has newer files. Returns whether anything changed."""
        response = await self._http.get(_BULK_URL, headers=_HEADERS)
        response.raise_for_status()
        files = {item["type"]: item for item in response.json()["data"]}
        cards, tags = files["oracle_cards"], files["oracle_tags"]
        version = f"{cards['updated_at']} {tags['updated_at']}"
        if version == self._version and (self._index is None or self._index.vectors is not None):
            return False

        self._folder.mkdir(parents=True, exist_ok=True)
        if version != self._version:
            # Without this file the saved copy counts as incomplete.
            self._version_file.unlink(missing_ok=True)
            await self._download(cards["jsonl_download_uri"], self._cards_file)
            await self._download(tags["jsonl_download_uri"], self._tags_file)
        records, tag_records = await asyncio.to_thread(self._read_saved)
        if not records:
            raise ValueError("Scryfall's card file has no cards we can use")
        await self._use(records, tag_records)
        self._version_file.write_text(version, encoding="utf-8")
        self._version = version
        return True

    async def _download(self, url: str, target: Path) -> None:
        temporary = target.with_suffix(".download")
        async with self._http.stream("GET", url, headers=_HEADERS, timeout=120.0) as response:
            response.raise_for_status()
            with temporary.open("wb") as out:
                async for chunk in response.aiter_raw():
                    out.write(chunk)
        temporary.replace(target)

    async def _use(self, records: list[CardRecord], tags: list[TagRecord]) -> None:
        vectors = await self._vectors_for(records)
        self._index = await asyncio.to_thread(CardIndex, records, tags, vectors)
        self._first_attempt_done.set()
        logger.info(
            "Card index ready: %d cards, %d tags, meaning search %s",
            len(records),
            len(self._index.tag_sizes()),
            "on" if vectors is not None else "off",
        )

    async def _vectors_for(self, records: list[CardRecord]) -> Vector | None:
        """Reuse saved vectors and embed the rest. None if that isn't possible right now."""
        texts = [embedding_text(r.card) for r in records]
        recipe = f"{self._settings.embedding_model}:{self._settings.embedding_dimensions}:"
        keys = [
            hashlib.sha1((recipe + t).encode(), usedforsecurity=False).hexdigest() for t in texts
        ]
        known = await asyncio.to_thread(self._read_vectors)
        missing = [i for i, key in enumerate(keys) if key not in known]
        if missing:
            if not self._settings.decision_api_key:
                logger.warning("No DECISION_API_KEY, so cards can't be searched by meaning")
                return None
            logger.info("Embedding %d cards", len(missing))
            try:
                fresh = await embed([texts[i] for i in missing], self._http, self._settings)
            except ModelAPIError as exc:
                logger.warning("Could not embed cards, so searching without meaning: %s", exc)
                return None
            known |= {keys[i]: row for i, row in zip(missing, fresh, strict=True)}

        vectors = np.stack([known[key] for key in keys])
        if missing:
            await asyncio.to_thread(self._write_vectors, keys, vectors)
        return vectors

    def _read_vectors(self) -> dict[str, Vector]:
        if not self._vectors_file.exists():
            return {}
        try:
            with np.load(self._vectors_file) as saved:
                return dict(zip(json.loads(str(saved["keys"])), saved["vectors"], strict=True))
        except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
            logger.warning("Ignoring unreadable saved vectors: %s", exc)
            return {}

    def _write_vectors(self, keys: list[str], vectors: Vector) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        temporary = self._folder / "vectors.tmp.npz"
        np.savez(temporary, keys=np.array(json.dumps(keys)), vectors=vectors)
        temporary.replace(self._vectors_file)
