"""Tests for our own copy of the cards: reading, ranking, storing and refreshing."""

import asyncio
import base64
import gc
import gzip
import hashlib
import json
import time
import weakref
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from app.cards.files import CardRecord, TagRecord, parse_card, read_card_file, read_tag_file
from app.cards.index import Angle, CardIndex, pick_cards, tokenize
from app.cards.saved import SavedCards
from app.cards.store import CardStore, CardsUnavailableError
from app.cards.update import CardUpdateError, update_in_own_process, update_saved_cards
from app.config import Settings
from app.schemas.card import Card, CardFace
from app.schemas.filters import CardType, Color, FilterState, Format

_TEST_JWT_SECRET_SETTING = "jwt_" + "secret"


def _settings(folder: Path, **overrides: object) -> Settings:
    base: dict[str, object] = {
        _TEST_JWT_SECRET_SETTING: "x" * 32,
        "card_data_dir": str(folder),
        "decision_api_key": "k",
        "embedding_dimensions": 8,
        "model_retry_backoff_seconds": 0,
        "card_data_wait_seconds": 0.01,
    }
    return Settings(**(base | overrides))  # pyright: ignore[reportArgumentType]


def _record(name: str, text: str = "", **overrides: Any) -> CardRecord:
    legal = overrides.pop("legal", ["commander"])
    fields: dict[str, Any] = {
        "id": f"id-{name}",
        "name": name,
        "type_line": "Creature",
        "oracle_text": text,
        "colors": [],
        "color_identity": [],
        "cmc": 2.0,
    }
    card = Card.model_validate(fields | overrides)
    return CardRecord(oracle_id=f"o-{name}", card=card, legal_formats=legal, keywords=[])


def _raw_card(name: str, **overrides: Any) -> dict[str, Any]:
    return {
        "id": f"id-{name}",
        "oracle_id": f"o-{name}",
        "name": name,
        "type_line": "Creature",
        "oracle_text": f"{name} draws a card.",
        "colors": ["U"],
        "color_identity": ["U"],
        "cmc": 1.0,
        "legalities": {"commander": "legal", "modern": "banned", "vintage": "restricted"},
    } | overrides


def _raw_tag(slug: str, cards: list[str], children: list[str] | None = None) -> dict[str, Any]:
    return {
        "id": f"t-{slug}",
        "slug": slug,
        "description": None,
        "child_ids": [f"t-{c}" for c in children or []],
        "taggings": [{"oracle_id": f"o-{c}", "weight": "median"} for c in cards],
    }


def _gz(rows: list[dict[str, Any]]) -> bytes:
    return gzip.compress("\n".join(json.dumps(r) for r in rows).encode())


def _names(index: CardIndex, scores: Any) -> list[str]:
    order = np.argsort(-scores, kind="stable")
    return [index.cards[i].name for i in order if scores[i] > 0]


# --- Reading Scryfall's files ---


def test_reads_playable_cards_and_drops_the_rest(tmp_path: Path) -> None:
    face = {"name": "Day", "oracle_text": "a", "colors": ["W"]}
    rows = [
        _raw_card("Opt"),
        _raw_card("Treasure", legalities={"commander": "not_legal"}),
        _raw_card("Day // Night", card_faces=[face, face | {"name": "Night", "colors": ["B"]}]),
    ]
    del rows[2]["colors"]
    path = tmp_path / "cards.jsonl.gz"
    path.write_bytes(_gz(rows))

    records = read_card_file(path)

    assert [r.card.name for r in records] == ["Opt", "Day // Night"]
    assert records[0].legal_formats == ["commander", "vintage"]
    assert records[1].card.colors == ["B", "W"]


def test_broad_tag_includes_cards_of_narrower_tags(tmp_path: Path) -> None:
    path = tmp_path / "tags.jsonl.gz"
    # The two tags point at each other, which must not loop forever.
    rows = [_raw_tag("removal", ["A"], ["burn"]), _raw_tag("burn", ["B"], ["removal"])]
    path.write_bytes(_gz(rows))
    tags = {t.slug: t.oracle_ids for t in read_tag_file(path)}
    assert tags["removal"] == ["o-A", "o-B"]


# --- Ranking ---


def test_tokenize_keeps_mana_symbols_and_drops_plurals() -> None:
    assert tokenize("Draws {T}: Add {G/W}, two 1/1 Glass creatures") == [
        "draw",
        "{t}",
        "add",
        "{g/w}",
        "two",
        "1/1",
        "glass",
        "creature",
    ]


def test_angle_finds_cards_by_tag_wording_and_name() -> None:
    index = CardIndex(
        [
            _record("Seer", "Sacrifice a creature: Scry 1."),
            _record("Altar", "Sacrifice a creature: Add {C}{C}."),
            _record("Bear", "Vigilance"),
            _record("Front // Back", card_faces=[CardFace(name="Front"), CardFace(name="Back")]),
        ],
        [TagRecord("sacrifice-outlet", "", ["o-Seer", "o-Altar", "o-unknown"])],
        None,
    )
    everything = index.filter_mask(FilterState())

    by_tag = index.rank_angle(Angle("a", tags=["sacrifice-outlet", "made-up"]), None, everything)
    by_words = index.rank_angle(Angle("a", wordings=["add {C}{C}"]), None, everything)
    by_name = index.rank_angle(Angle("a", cards=["back", "Not A Card"]), None, everything)

    assert set(_names(index, by_tag)) == {"Seer", "Altar"}
    assert by_tag[0] == by_tag[1]
    assert _names(index, by_words)[0] == "Altar"
    assert _names(index, by_name) == ["Front // Back"]


def test_angle_finds_cards_by_meaning() -> None:
    vectors = np.array([[1, 0], [0, 1]], np.float32)
    index = CardIndex([_record("A"), _record("B")], [], vectors)
    scores = index.rank_angle(Angle("a"), np.array([0.1, 0.9], np.float32), np.ones(2, np.bool_))
    assert _names(index, scores) == ["B", "A"]


@pytest.mark.parametrize("has_vectors", [True, False])
def test_learns_what_good_cards_share(has_vectors: bool) -> None:
    index = CardIndex(
        [
            _record("Altar", "Sacrifice a creature: Add {C}."),
            _record("Seer", "Sacrifice a creature: Scry 1."),
            _record("Doctor", "Pay 1 life, Sacrifice another creature: Draw a card."),
            _record("Angel", "Flying"),
            _record("Bird", "Flying"),
            _record("Bear", ""),
        ],
        [TagRecord("outlet", "", ["o-Altar", "o-Doctor"])],
        np.array([[1, 0], [1, 0], [0.8, 0.6], [0, 1], [0, 1], [0, 1]], np.float32)
        if has_vectors
        else None,
    )
    everything = np.ones(6, np.bool_)
    scores = index.rank_learned({0: 1.0, 1: 0.9, 3: 0.0}, everything)
    scores[[0, 1, 3]] = 0
    assert _names(index, scores)[0] == "Doctor"
    assert not index.rank_learned({3: 0.0}, everything).any()


def test_angle_limits_apply() -> None:
    index = CardIndex(
        [
            _record("Big", "flying", power="5", toughness="5", type_line="Creature Dragon"),
            _record("Small", "flying", power="1", toughness="1", type_line="Creature Bird"),
            _record("Star", "flying", power="*", toughness="*", type_line="Creature Dragon"),
        ],
        [],
        None,
    )
    angle = Angle("a", wordings=["flying"], types=["dragon"], min_power=4)
    assert _names(index, index.rank_angle(angle, None, np.ones(3, np.bool_))) == ["Big"]


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        (FilterState(), ["White", "Gold", "Rock"]),
        (FilterState(colors=[Color.W]), ["White", "Rock"]),
        (FilterState(colors=[Color.C]), ["Rock"]),
        (FilterState(colors=[Color.W, Color.U]), ["White", "Gold", "Rock"]),
        (FilterState(colors=[Color.W], color_filter_mode="color"), ["White", "Gold", "Rock"]),
        (FilterState(format=Format.modern), ["Gold"]),
        (FilterState(format=Format.pauper), []),
        (FilterState(max_cmc=1), ["White"]),
        (FilterState(card_types=[CardType.artifact]), ["Gold", "Rock"]),
        (FilterState(card_types=[CardType.artifact, CardType.creature]), ["Gold"]),
    ],
)
def test_filters(filters: FilterState, expected: list[str]) -> None:
    index = CardIndex(
        [
            _record("White", color_identity=["W"], colors=["W"], cmc=1.0),
            _record(
                "Gold",
                color_identity=["W", "U"],
                colors=["W"],
                type_line="Artifact Creature",
                legal=["commander", "modern"],
            ),
            _record("Rock", type_line="Artifact"),
        ],
        [],
        None,
    )
    mask = index.filter_mask(filters)
    assert [c.name for c, ok in zip(index.cards, mask, strict=True) if ok] == expected


def test_pick_cards_gives_every_angle_a_turn() -> None:
    popular = np.array([9, 8, 7, 6, 5, 0, 0], np.float32)
    unusual = np.array([0, 0, 0, 0, 0, 0.2, 0.1], np.float32)
    picked = pick_cards([popular, unusual], 4)
    assert picked[:2] == [0, 1]
    assert set(picked) == {0, 1, 2, 5}


def test_pick_cards_stops_when_nothing_is_left() -> None:
    assert pick_cards([np.array([1, 0], np.float32)], 10) == [0]
    assert pick_cards([], 10) == []


# --- Storing and refreshing ---


class FakeScryfall:
    """Serves bulk files and embeddings, and counts what was asked for."""

    def __init__(self) -> None:
        self.version = "1"
        self.cards = [_raw_card("Opt"), _raw_card("Shock")]
        self.downloads = 0
        self.embedded: list[str] = []
        self.embeddings_work = True

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/bulk-data"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "type": kind,
                            "updated_at": self.version,
                            "jsonl_download_uri": f"https://data.test/{kind}",
                        }
                        for kind in ("oracle_cards", "oracle_tags")
                    ]
                },
            )
        if url.startswith("https://data.test/"):
            self.downloads += 1
            rows = self.cards if "cards" in url else [_raw_tag("draw", ["Opt"])]
            return httpx.Response(200, stream=httpx.ByteStream(_gz(rows)))
        if not self.embeddings_work:
            return httpx.Response(402)
        texts = json.loads(request.content)["input"]
        self.embedded += texts
        return httpx.Response(200, json={"data": [_embedding(i, t) for i, t in enumerate(texts)]})

    def store(self, settings: Settings) -> CardStore:
        async def update(settings: Settings, retry_vectors: bool) -> bool:
            async with httpx.AsyncClient(transport=httpx.MockTransport(self)) as http:
                return await update_saved_cards(http, settings, retry_vectors)

        return CardStore(settings, update)


def _embedding(index: int, text: str) -> dict[str, object]:
    digest = hashlib.sha256(text.encode()).digest()
    vector = np.frombuffer(digest, np.uint8).astype("<f4")
    return {"index": index, "embedding": base64.b64encode(vector.tobytes()).decode()}


async def test_store_downloads_once_and_reloads_from_disk(tmp_path: Path) -> None:
    source = FakeScryfall()
    settings = _settings(tmp_path)
    store = source.store(settings)
    with pytest.raises(CardsUnavailableError):
        await store.get()

    assert await store.refresh()
    assert not await store.refresh()
    index = await store.get()
    assert [c.name for c in index.cards] == ["Opt", "Shock"]
    assert index.tag_sizes() == {"draw": 1}
    assert index.vectors is not None
    assert np.linalg.norm(index.vectors, axis=1) == pytest.approx([1, 1])
    assert source.downloads == 2

    restarted = source.store(settings)
    await restarted.load_saved()
    assert len(await restarted.get()) == 2
    assert source.downloads == 2
    assert len(source.embedded) == 2


async def test_refresh_only_embeds_new_or_reworded_cards(tmp_path: Path) -> None:
    source = FakeScryfall()
    store = source.store(_settings(tmp_path))
    await store.refresh()

    source.version = "2"
    source.embedded.clear()
    source.cards.append(_raw_card("Ponder"))
    assert await store.refresh()

    assert [t.split(" | ")[0] for t in source.embedded] == ["Ponder"]
    assert len(await store.get()) == 3


async def test_search_still_works_when_embedding_fails(tmp_path: Path) -> None:
    source = FakeScryfall()
    source.embeddings_work = False
    store = source.store(_settings(tmp_path))
    await store.refresh()
    assert (await store.get()).vectors is None

    # The next refresh tries again even though Scryfall has nothing new.
    source.embeddings_work = True
    assert await store.refresh()
    assert (await store.get()).vectors is not None
    assert source.downloads == 2


async def test_interrupted_download_is_not_used(tmp_path: Path) -> None:
    source = FakeScryfall()
    settings = _settings(tmp_path)
    store = source.store(settings)
    await store.refresh()

    source.version = "2"
    source.cards = []
    with pytest.raises(ValueError, match="no cards"):
        await store.refresh()
    assert len(await store.get()) == 2  # Keeps serving the copy in memory

    restarted = source.store(settings)
    await restarted.load_saved()
    with pytest.raises(CardsUnavailableError):
        await restarted.get()


async def test_damaged_vector_file_is_rebuilt(tmp_path: Path) -> None:
    source = FakeScryfall()
    settings = _settings(tmp_path)
    await source.store(settings).refresh()
    (tmp_path / "vectors.npz").write_bytes(b"not a zip file")

    restarted = source.store(settings)
    await restarted.load_saved()
    assert (await restarted.get()).vectors is None
    assert await restarted.refresh()
    assert (await restarted.get()).vectors is not None
    assert source.downloads == 2


async def test_unreadable_saved_cards_are_downloaded_again(tmp_path: Path) -> None:
    source = FakeScryfall()
    settings = _settings(tmp_path)
    await source.store(settings).refresh()
    (tmp_path / "cards.jsonl.gz").write_bytes(b"not a gzip file")

    restarted = source.store(settings)
    with pytest.raises(gzip.BadGzipFile):
        await restarted.load_saved()
    assert await restarted.refresh()
    assert len(await restarted.get()) == 2


async def test_new_cards_replace_the_old_ones_without_holding_both(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = FakeScryfall()
    store = source.store(_settings(tmp_path, card_data_wait_seconds=5))
    await store.refresh()
    old = weakref.ref(await store.get())
    load_index = SavedCards.load_index
    old_was_gone: list[bool] = []

    def load(saved: SavedCards) -> CardIndex:
        gc.collect()
        old_was_gone.append(old() is None)
        time.sleep(0.05)  # Long enough for the search below to arrive
        return load_index(saved)

    monkeypatch.setattr(SavedCards, "load_index", load)
    source.version = "2"
    source.cards.append(_raw_card("Ponder"))
    refresh = asyncio.create_task(store.refresh())
    async with asyncio.timeout(5):
        while not old_was_gone:
            await asyncio.sleep(0.001)

    assert len(await store.get()) == 3  # A search that arrives during the swap waits for it
    assert await refresh
    assert old_was_gone == [True]


async def test_update_process_reports_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")  # Nothing answers here
    with pytest.raises(CardUpdateError):
        await update_in_own_process(_settings(tmp_path), retry_vectors=False)


# --- Parsing one card ---


def test_two_sided_card_keeps_each_side() -> None:
    card = parse_card(
        {
            "id": "mdfc",
            "name": "Malakir Rebirth // Malakir Mire",
            "type_line": "Instant // Land",
            "card_faces": [
                {
                    "name": "Malakir Rebirth",
                    "mana_cost": "{B}",
                    "type_line": "Instant",
                    "image_uris": {"normal": "https://example.com/front.jpg"},
                },
                {
                    "name": "Malakir Mire",
                    "type_line": "Land",
                    "image_uris": {"normal": "https://example.com/back.jpg"},
                },
            ],
        }
    )
    front, back = card.card_faces
    assert (front.name, front.mana_cost, back.type_line) == ("Malakir Rebirth", "{B}", "Land")
    assert card.image_uris is None
    assert front.image_uris is not None
    assert back.image_uris is not None
    assert back.image_uris.normal == "https://example.com/back.jpg"


def test_missing_card_text_becomes_empty() -> None:
    card = parse_card({"id": "x", "name": "Delver of Secrets"})
    assert (card.mana_cost, card.oracle_text) == ("", "")
