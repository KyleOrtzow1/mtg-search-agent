"""Tests for ScryfallClient — rate limiting and pagination."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from app.config import Settings
from app.scryfall.client import ScryfallClient
from app.scryfall.exceptions import ScryfallError


def _make_settings(**overrides: object) -> Settings:
    base = {
        "jwt_secret": "test-secret-that-is-long-enough-12345",
        "scryfall_rate_limit_ms": 100,
        "scryfall_max_pages": 2,
        "max_results_per_search": 500,
    }
    base.update(overrides)
    return Settings(**base)  # pyright: ignore[reportArgumentType]


def _card_stub(name: str = "Test Card") -> dict:
    return {
        "id": "abc-123",
        "name": name,
        "mana_cost": "{1}{U}",
        "type_line": "Instant",
        "oracle_text": "Draw a card.",
        "colors": ["U"],
        "color_identity": ["U"],
        "cmc": 2.0,
        "image_uris": None,
    }


def _search_response(
    cards: list[dict], has_more: bool = False, next_page: str | None = None
) -> dict:
    result: dict = {"data": cards, "has_more": has_more}
    if next_page:
        result["next_page"] = next_page
    return result


async def test_rate_limiter_enforces_minimum_gap() -> None:
    """Rate limiter must sleep for the remaining gap on back-to-back requests."""
    settings = _make_settings(scryfall_rate_limit_ms=150)

    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.json.return_value = _search_response([_card_stub()])

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(return_value=response)

    sleep_mock = AsyncMock()
    # Call 1: elapsed = (1000.0 - 0.0) * 1000 = huge → no sleep; _last_request_at = 1000.0
    # Call 2: elapsed = (1000.05 - 1000.0) * 1000 = 50 ms < 150 ms → sleep(0.1)
    mono_values = iter([1000.0, 1000.0, 1000.05, 1000.05])

    with (
        patch("app.scryfall.client.asyncio.sleep", sleep_mock),
        patch("app.scryfall.client.time.monotonic", side_effect=mono_values),
    ):
        client = ScryfallClient(http_client)
        await client.search("t:creature", settings)
        await client.search("t:instant", settings)

    sleep_mock.assert_called_once()
    sleep_seconds = sleep_mock.call_args[0][0]
    assert abs(sleep_seconds - 0.1) < 0.001  # (150 - 50) / 1000 = 0.1 s


async def test_pagination_stops_at_max_pages() -> None:
    """Client must not follow more than SCRYFALL_MAX_PAGES pages."""
    settings = _make_settings(scryfall_max_pages=2, scryfall_rate_limit_ms=0)

    page1 = _search_response(
        [_card_stub("Card A")],
        has_more=True,
        next_page="https://api.scryfall.com/cards/search?page=2",
    )
    page2 = _search_response(
        [_card_stub("Card B")],
        has_more=True,
        next_page="https://api.scryfall.com/cards/search?page=3",
    )

    response1 = MagicMock(spec=httpx.Response)
    response1.status_code = 200
    response1.json.return_value = page1

    response2 = MagicMock(spec=httpx.Response)
    response2.status_code = 200
    response2.json.return_value = page2

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(side_effect=[response1, response2])

    client = ScryfallClient(http_client)
    cards = await client.search("t:creature", settings)

    assert len(cards) == 2
    assert http_client.get.call_count == 2  # stopped at page 2, did not fetch page 3


async def test_max_results_cap_respected() -> None:
    """Results are capped at MAX_RESULTS_PER_SEARCH even if pages have more cards."""
    settings = _make_settings(
        scryfall_max_pages=10, max_results_per_search=2, scryfall_rate_limit_ms=0
    )

    page = _search_response([_card_stub("A"), _card_stub("B"), _card_stub("C")], has_more=False)
    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.json.return_value = page

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(return_value=response)

    client = ScryfallClient(http_client)
    cards = await client.search("t:creature", settings)

    assert len(cards) == 2


async def test_404_returns_empty_list() -> None:
    """A 404 from Scryfall (no results) should yield an empty list, not an error."""
    settings = _make_settings(scryfall_rate_limit_ms=0)

    response = MagicMock(spec=httpx.Response)
    response.status_code = 404
    response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "404", request=MagicMock(), response=response
    )

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(return_value=response)

    client = ScryfallClient(http_client)
    cards = await client.search("impossible:query", settings)

    assert cards == []


async def test_5xx_raises_scryfall_error() -> None:
    """A 5xx response should raise ScryfallError with the status code."""
    settings = _make_settings(scryfall_rate_limit_ms=0)

    response = MagicMock(spec=httpx.Response)
    response.status_code = 503

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(return_value=response)

    client = ScryfallClient(http_client)
    with pytest.raises(ScryfallError) as exc_info:
        await client.search("t:creature", settings)

    assert exc_info.value.status_code == 503


async def test_network_error_raises_scryfall_error() -> None:
    """A network-level failure should raise ScryfallError."""
    settings = _make_settings(scryfall_rate_limit_ms=0)

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(side_effect=httpx.ConnectError("connection refused"))

    client = ScryfallClient(http_client)
    with pytest.raises(ScryfallError):
        await client.search("t:creature", settings)


async def test_parse_card_mdfc_populates_card_faces() -> None:
    """_parse_card must populate card_faces from a Scryfall MDFC payload."""
    settings = _make_settings(scryfall_rate_limit_ms=0)

    raw_card = {
        "id": "mdfc-001",
        "name": "Spikefield Hazard // Spikefield Cave",
        "type_line": "Instant // Land",
        "colors": ["R"],
        "color_identity": ["R"],
        "cmc": 1.0,
        "card_faces": [
            {
                "name": "Spikefield Hazard",
                "mana_cost": "{R}",
                "type_line": "Instant",
                "oracle_text": "Spikefield Hazard deals 1 damage to any target.",
            },
            {
                "name": "Spikefield Cave",
                "mana_cost": "",
                "type_line": "Land",
                "oracle_text": "{T}: Add {R}.",
            },
        ],
    }
    page = _search_response([raw_card])
    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.json.return_value = page

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(return_value=response)

    client = ScryfallClient(http_client)
    cards = await client.search("layout:modal_dfc", settings)

    assert len(cards) == 1
    card = cards[0]
    assert len(card.card_faces) == 2
    assert card.card_faces[0].name == "Spikefield Hazard"
    assert card.card_faces[0].mana_cost == "{R}"
    assert card.card_faces[0].oracle_text == "Spikefield Hazard deals 1 damage to any target."
    assert card.card_faces[1].name == "Spikefield Cave"
    assert card.card_faces[1].type_line == "Land"


async def test_parse_card_mdfc_face_image_uris() -> None:
    """Per-face image_uris must be parsed into CardFace.image_uris for MDFCs."""
    settings = _make_settings(scryfall_rate_limit_ms=0)

    raw_card = {
        "id": "mdfc-002",
        "name": "Malakir Rebirth // Malakir Mending",
        "type_line": "Instant // Land",
        "colors": ["B"],
        "color_identity": ["B"],
        "cmc": 1.0,
        "card_faces": [
            {
                "name": "Malakir Rebirth",
                "mana_cost": "{B}",
                "type_line": "Instant",
                "oracle_text": "...",
                "image_uris": {"normal": "https://example.com/front.jpg"},
            },
            {
                "name": "Malakir Mending",
                "mana_cost": "",
                "type_line": "Land",
                "oracle_text": "...",
                "image_uris": {"normal": "https://example.com/back.jpg"},
            },
        ],
    }
    page = _search_response([raw_card])
    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.json.return_value = page

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(return_value=response)

    client = ScryfallClient(http_client)
    cards = await client.search("layout:modal_dfc", settings)

    card = cards[0]
    assert card.image_uris is None
    assert card.card_faces[0].image_uris is not None
    assert card.card_faces[0].image_uris.normal == "https://example.com/front.jpg"
    assert card.card_faces[1].image_uris is not None
    assert card.card_faces[1].image_uris.normal == "https://example.com/back.jpg"


async def test_missing_fields_default_to_empty_string() -> None:
    """Cards missing mana_cost / oracle_text should parse with empty-string defaults."""
    settings = _make_settings(scryfall_rate_limit_ms=0)

    raw_card = {
        "id": "dfc-001",
        "name": "Delver of Secrets",
        # mana_cost and oracle_text intentionally absent (DFC card_faces pattern)
        "type_line": "Creature — Human Wizard",
        "colors": ["U"],
        "color_identity": ["U"],
        "cmc": 1.0,
    }
    page = _search_response([raw_card])
    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.json.return_value = page

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(return_value=response)

    client = ScryfallClient(http_client)
    cards = await client.search("t:creature", settings)

    assert len(cards) == 1
    assert cards[0].mana_cost == ""
    assert cards[0].oracle_text == ""
