"""Read Scryfall's daily bulk files into what the card index needs."""

import gzip
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.schemas.card import Card, CardFace
from app.schemas.filters import Format

# A card belongs if any of these formats has ever allowed it. This leaves out tokens, art
# cards, joke cards and cards that only exist in Arena's own formats.
_FORMATS = [f.value for f in Format]
_PLAYABLE = {"legal", "restricted"}


@dataclass(frozen=True)
class CardRecord:
    oracle_id: str
    card: Card
    legal_formats: list[str]
    keywords: list[str]


@dataclass(frozen=True)
class TagRecord:
    slug: str
    description: str
    oracle_ids: list[str] = field(default_factory=list)  # Includes cards from narrower tags


def _read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as lines:
        for line in lines:
            if line.strip():
                yield json.loads(line)


def parse_card(raw: dict[str, Any]) -> Card:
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


def _parse_record(raw: dict[str, Any]) -> CardRecord | None:
    legalities = raw.get("legalities", {})
    if "oracle_id" not in raw or all(
        legalities.get(f, "not_legal") == "not_legal" for f in _FORMATS
    ):
        return None

    if "colors" not in raw:
        # Cards with two separate faces only list colors on each face.
        faces = raw.get("card_faces", [])
        raw = raw | {"colors": sorted({c for f in faces for c in f.get("colors", [])})}
    return CardRecord(
        oracle_id=raw["oracle_id"],
        card=parse_card(raw),
        legal_formats=[f for f in _FORMATS if legalities.get(f) in _PLAYABLE],
        keywords=raw.get("keywords", []),
    )


def read_card_file(path: Path) -> list[CardRecord]:
    records = (_parse_record(raw) for raw in _read_jsonl(path))
    return [r for r in records if r is not None]


def read_tag_file(path: Path) -> list[TagRecord]:
    """Read every tag. A broad tag also gets the cards of the narrower tags under it."""
    tags = {raw["id"]: raw for raw in _read_jsonl(path)}

    def with_descendants(tag_id: str) -> set[str]:
        seen: set[str] = set()
        waiting = [tag_id]
        while waiting:
            current = waiting.pop()
            if current in seen or current not in tags:
                continue
            seen.add(current)
            waiting += tags[current].get("child_ids", [])
        return seen

    records: list[TagRecord] = []
    for tag_id, raw in tags.items():
        ids = {
            tagging["oracle_id"]
            for t in with_descendants(tag_id)
            for tagging in tags[t]["taggings"]
        }
        records.append(TagRecord(raw["slug"], raw.get("description") or "", sorted(ids)))
    return sorted(records, key=lambda t: t.slug)
