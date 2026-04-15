"""Tests for tag_search — fuzzy matching and fallback loading."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx
from app.scryfall.tag_search import _parse_tags, fuzzy_search, load_tags

# Minimal HTML containing a few oracletag and otag anchors
_SAMPLE_HTML = """
<a href="/search?q=oracletag%3Adraw-a-card">Draw a Card</a>
<a href="/search?q=oracletag%3Alifegain">Lifegain</a>
<a href="/search?q=otag%3Afly-ability">Flying</a>
<a href="/search?q=oracletag%3Acounters">Counters</a>
"""

_SAMPLE_TAGS = ["draw-a-card", "lifegain", "fly-ability", "counters"]


# ---------------------------------------------------------------------------
# _parse_tags
# ---------------------------------------------------------------------------


def test_parse_tags_extracts_oracletag_slugs() -> None:
    tags = _parse_tags(_SAMPLE_HTML)
    assert "draw-a-card" in tags
    assert "lifegain" in tags
    assert "counters" in tags


def test_parse_tags_extracts_otag_slugs() -> None:
    tags = _parse_tags(_SAMPLE_HTML)
    assert "fly-ability" in tags


def test_parse_tags_deduplicates() -> None:
    html = _SAMPLE_HTML + '<a href="/search?q=oracletag%3Adraw-a-card">Duplicate</a>'
    tags = _parse_tags(html)
    assert tags.count("draw-a-card") == 1


def test_parse_tags_empty_html() -> None:
    assert _parse_tags("<html><body>no tags here</body></html>") == []


# ---------------------------------------------------------------------------
# load_tags — live fetch
# ---------------------------------------------------------------------------


async def test_load_tags_uses_live_page(tmp_path: Path) -> None:
    fallback = tmp_path / "tags.json"
    fallback.write_text(json.dumps(["fallback-tag"]))

    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.text = _SAMPLE_HTML
    response.raise_for_status = MagicMock()

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(return_value=response)

    tags = await load_tags(http_client, fallback)

    assert "draw-a-card" in tags
    assert "fallback-tag" not in tags


# ---------------------------------------------------------------------------
# load_tags — fallback
# ---------------------------------------------------------------------------


async def test_load_tags_falls_back_on_http_error(tmp_path: Path) -> None:
    fallback = tmp_path / "tags.json"
    fallback.write_text(json.dumps(["fallback-tag", "another-tag"]))

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(side_effect=httpx.ConnectError("down"))

    tags = await load_tags(http_client, fallback)

    assert tags == ["fallback-tag", "another-tag"]


async def test_load_tags_falls_back_when_page_has_no_tags(tmp_path: Path) -> None:
    fallback = tmp_path / "tags.json"
    fallback.write_text(json.dumps(["snapshot-tag"]))

    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.text = "<html>no tags</html>"
    response.raise_for_status = MagicMock()

    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(return_value=response)

    tags = await load_tags(http_client, fallback)

    assert tags == ["snapshot-tag"]


# ---------------------------------------------------------------------------
# fuzzy_search
# ---------------------------------------------------------------------------


def test_fuzzy_search_finds_close_match() -> None:
    tags = ["draw-a-card", "lifegain", "flying", "deathtouch", "trample"]
    results = fuzzy_search(tags, "draw card", threshold=60, max_results=5)
    assert "draw-a-card" in results


def test_fuzzy_search_respects_threshold() -> None:
    tags = ["draw-a-card", "trample"]
    # "xyz" should not match anything above threshold 60
    results = fuzzy_search(tags, "xyz", threshold=60, max_results=5)
    assert results == []


def test_fuzzy_search_respects_max_results() -> None:
    tags = [f"ability-{i}" for i in range(20)]
    results = fuzzy_search(tags, "ability", threshold=1, max_results=3)
    assert len(results) <= 3


def test_fuzzy_search_empty_query() -> None:
    tags = ["draw-a-card", "lifegain"]
    results = fuzzy_search(tags, "   ", threshold=60, max_results=10)
    assert results == []
