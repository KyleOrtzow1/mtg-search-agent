"""Keep our own copy of the cards in memory, and refresh it daily."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from app.cards.index import CardIndex
from app.cards.saved import SavedCards
from app.cards.update import update_in_own_process
from app.config import Settings

logger = logging.getLogger(__name__)

_RETRY_SECONDS = 15 * 60

type Update = Callable[[Settings, bool], Awaitable[bool]]


class CardsUnavailableError(Exception):
    """There is no copy of the cards to search yet."""


class CardStore:
    def __init__(self, settings: Settings, update: Update = update_in_own_process) -> None:
        self._settings = settings
        self._update = update
        self._saved = SavedCards(settings)
        self._index: CardIndex | None = None
        self._attempt_done = asyncio.Event()

    async def get(self) -> CardIndex:
        """Return the index, waiting if the cards are being downloaded or loaded."""
        if self._index is None:
            try:
                async with asyncio.timeout(self._settings.card_data_wait_seconds):
                    await self._attempt_done.wait()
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
                if self._can_add_vectors():
                    delay = min(delay, _RETRY_SECONDS)
            except Exception:
                logger.exception("Card refresh failed")
                delay = min(delay, _RETRY_SECONDS)
            self._attempt_done.set()
            await asyncio.sleep(delay)

    async def load_saved(self) -> None:
        """Use the copy on disk, if there is a complete one.

        This lets go of the current cards first, because holding two copies at once leaves
        the process using far more memory for good. Searches that are already running keep the
        old cards, and new ones wait about ten seconds in `get`.
        """
        if not self._saved.version:
            return
        self._attempt_done.clear()
        self._index = None
        try:
            self._index = await asyncio.to_thread(self._saved.load_index)
        except Exception:
            self._saved.mark_incomplete()  # So the next refresh downloads it again
            raise
        self._attempt_done.set()
        logger.info(
            "Card index ready: %d cards, %d tags, meaning search %s",
            len(self._index),
            len(self._index.tag_sizes()),
            "on" if self._index.vectors is not None else "off",
        )

    async def refresh(self) -> bool:
        """Load newer cards if Scryfall has any. Returns whether anything changed."""
        if not await self._update(self._settings, self._can_add_vectors()) and self._index:
            return False
        await self.load_saved()
        return True

    def _can_add_vectors(self) -> bool:
        has_none = self._index is not None and self._index.vectors is None
        return has_none and bool(self._settings.decision_api_key)
