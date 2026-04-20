import asyncio
import logging
import time

import httpx

from app.config import Settings
from app.schemas.card import Card, CardFace
from app.scryfall.exceptions import ScryfallError

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.scryfall.com"


class ScryfallClient:
    """Rate-limited async Scryfall API client."""

    def __init__(self, http_client: httpx.AsyncClient) -> None:
        self._http = http_client
        self._lock = asyncio.Lock()
        self._last_request_at: float = 0.0

    async def _get(self, url: str, rate_limit_ms: int) -> dict:
        """
        Make a rate-limited GET request and return the JSON body.

        The lock covers the entire sleep + request sequence so that concurrent
        callers cannot interleave and fire within the minimum gap.
        """
        async with self._lock:
            elapsed_ms = (time.monotonic() - self._last_request_at) * 1000
            if elapsed_ms < rate_limit_ms:
                await asyncio.sleep((rate_limit_ms - elapsed_ms) / 1000)

            try:
                response = await self._http.get(url)
            except (httpx.ConnectError, httpx.TimeoutException) as exc:
                raise ScryfallError(f"Network error reaching Scryfall: {exc}") from exc
            finally:
                self._last_request_at = time.monotonic()

        if response.status_code >= 500:
            raise ScryfallError(
                f"Scryfall server error: {response.status_code}",
                status_code=response.status_code,
            )

        response.raise_for_status()
        return response.json()  # type: ignore[no-any-return]

    async def search(self, query: str, settings: Settings) -> list[Card]:
        """
        Search Scryfall with the given query string.

        Follows pagination up to SCRYFALL_MAX_PAGES and caps total results at
        MAX_RESULTS_PER_SEARCH.  Each page fetch passes through the rate limiter.
        """
        cards: list[Card] = []
        first_url = str(
            httpx.URL(f"{_BASE_URL}/cards/search").copy_merge_params(
                {"q": query, "unique": "cards"}
            )
        )
        url: str | None = first_url
        page = 0

        while url is not None and page < settings.scryfall_max_pages:
            try:
                data = await self._get(url, settings.scryfall_rate_limit_ms)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 404:
                    # Scryfall returns 404 for searches with no results
                    break
                raise ScryfallError(
                    f"Scryfall returned {exc.response.status_code}",
                    status_code=exc.response.status_code,
                ) from exc

            page += 1

            for raw in data.get("data", []):
                if len(cards) >= settings.max_results_per_search:
                    return cards
                cards.append(_parse_card(raw))

            url = data.get("next_page") if data.get("has_more") else None

        return cards


def _parse_card(raw: dict) -> Card:
    """Parse a raw Scryfall card object into a Card schema instance."""
    faces = [
        CardFace(
            name=f.get("name", ""),
            mana_cost=f.get("mana_cost", ""),
            type_line=f.get("type_line", ""),
            oracle_text=f.get("oracle_text", ""),
            image_uris=f.get("image_uris"),
        )
        for f in raw.get("card_faces", [])
    ]
    return Card(
        id=raw["id"],
        name=raw["name"],
        mana_cost=raw.get("mana_cost", ""),
        type_line=raw.get("type_line", ""),
        oracle_text=raw.get("oracle_text", ""),
        colors=raw.get("colors", []),
        color_identity=raw.get("color_identity", []),
        cmc=raw.get("cmc", 0.0),
        power=raw.get("power"),
        toughness=raw.get("toughness"),
        loyalty=raw.get("loyalty"),
        image_uris=raw.get("image_uris"),
        card_faces=faces,
    )
