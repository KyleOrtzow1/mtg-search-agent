import json
import logging
import re
from pathlib import Path

import httpx
from thefuzz import fuzz, process

logger = logging.getLogger(__name__)

_TAGGER_URL = "https://scryfall.com/docs/tagger-tags"
_TAG_PATTERN = re.compile(r"oracletag%3A([^\"&]+)|otag%3A([^\"&]+)")


async def load_tags(http_client: httpx.AsyncClient, fallback_path: Path) -> list[str]:
    """
    Fetch oracle tag slugs from the Scryfall tagger-tags page.

    Falls back to the bundled JSON snapshot if the fetch fails or the page
    yields no tags.  Logs which source was used.
    """
    try:
        response = await http_client.get(_TAGGER_URL)
        response.raise_for_status()
        tags = _parse_tags(response.text)
        if tags:
            logger.info("Loaded %d Scryfall oracle tags from live page", len(tags))
            return tags
        logger.warning("Live tag page returned 0 tags; falling back to snapshot")
    except Exception as exc:
        logger.warning("Failed to fetch Scryfall tags (%s); falling back to snapshot", exc)

    return _load_fallback(fallback_path)


def _parse_tags(html: str) -> list[str]:
    """Extract unique oracle tag slugs from Scryfall tagger-tags HTML."""
    slugs: set[str] = set()
    for match in _TAG_PATTERN.finditer(html):
        slug = match.group(1) or match.group(2)
        if slug:
            slugs.add(slug)
    return sorted(slugs)


def _load_fallback(path: Path) -> list[str]:
    with open(path) as f:
        tags: list[str] = json.load(f)
    logger.info("Loaded %d Scryfall oracle tags from snapshot %s", len(tags), path)
    return tags


def fuzzy_search(
    tags: list[str],
    query: str,
    threshold: int,
    max_results: int,
) -> list[str]:
    """
    Return up to *max_results* tag slugs that fuzzy-match *query*.

    Uses token_sort_ratio so multi-word queries match hyphenated slugs reliably.
    Only results scoring at or above *threshold* are returned.
    """
    if not query.strip():
        return []

    matches: list[tuple[str, int]] = process.extractBests(
        query,
        tags,
        scorer=fuzz.token_sort_ratio,
        score_cutoff=threshold,
        limit=max_results,
    )
    return [tag for tag, _ in matches]
