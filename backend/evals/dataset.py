"""Load the labelled test searches and the cards they name."""

import asyncio
import json
from pathlib import Path

import httpx
from app.schemas.card import Card
from app.schemas.filters import FilterState
from app.scryfall.client import _parse_card
from pydantic import BaseModel, ConfigDict, Field, model_validator

EVALS_DIR = Path(__file__).resolve().parent
SEARCHES_FILE = EVALS_DIR / "searches.json"
CARD_CACHE_FILE = EVALS_DIR / ".cache" / "cards.json"

_COLLECTION_URL = "https://api.scryfall.com/cards/collection"
_COLLECTION_LIMIT = 75  # Scryfall's maximum identifiers per request
_REQUEST_GAP_SECONDS = 0.6  # Scryfall allows two of these requests per second
_HEADERS = {"User-Agent": "mtg-search-agent-evals/1.0", "Accept": "application/json"}


class TestSearch(BaseModel):
    """One search with hand-labelled cards.

    `better` holds [winner, loser] pairs where the winner should rank higher.
    """

    __test__ = False  # Not a pytest class
    model_config = ConfigDict(extra="forbid")

    id: str
    query: str
    filters: FilterState = Field(default_factory=FilterState)
    checks: list[str] = Field(min_length=1)
    does: list[str] = Field(min_length=1)
    helps: list[str]
    neither: list[str] = Field(min_length=1)
    better: list[tuple[str, str]]

    @property
    def card_names(self) -> list[str]:
        return [*self.does, *self.helps, *self.neither]

    @model_validator(mode="after")
    def _check_labels(self) -> "TestSearch":
        names = self.card_names
        if len(names) != len(set(names)):
            raise ValueError(f"{self.id}: a card is labelled twice")
        fits = {*self.does, *self.helps}
        for winner, loser in self.better:
            if winner not in fits or loser not in fits:
                raise ValueError(f"{self.id}: '{winner}' over '{loser}' uses a card that isn't in")
        return self


def load_searches(path: Path = SEARCHES_FILE) -> list[TestSearch]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    searches = [TestSearch.model_validate(item) for item in raw]
    ids = [s.id for s in searches]
    if len(ids) != len(set(ids)):
        raise ValueError("Two test searches share an id")
    return searches


async def _fetch_cards(names: list[str], http: httpx.AsyncClient) -> dict[str, Card]:
    found: dict[str, Card] = {}
    for start in range(0, len(names), _COLLECTION_LIMIT):
        if start:
            await asyncio.sleep(_REQUEST_GAP_SECONDS)
        chunk = names[start : start + _COLLECTION_LIMIT]
        response = await http.post(
            _COLLECTION_URL,
            json={"identifiers": [{"name": name} for name in chunk]},
            headers=_HEADERS,
        )
        response.raise_for_status()
        for raw in response.json()["data"]:
            found[raw["name"]] = _parse_card(raw)
    return found


async def load_cards(
    searches: list[TestSearch], http: httpx.AsyncClient, cache_file: Path = CARD_CACHE_FILE
) -> dict[str, Card]:
    """Return every named card, fetching only the ones not already cached on disk."""
    names = sorted({name for s in searches for name in s.card_names})
    cards: dict[str, Card] = {}
    if cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        cards = {name: Card.model_validate(card) for name, card in cached.items()}

    missing = [name for name in names if name not in cards]
    if missing:
        cards |= await _fetch_cards(missing, http)
        unknown = [name for name in missing if name not in cards]
        if unknown:
            raise ValueError(f"Scryfall doesn't know these card names: {', '.join(unknown)}")
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(
            json.dumps({name: card.model_dump() for name, card in cards.items()}),
            encoding="utf-8",
        )
    return cards
