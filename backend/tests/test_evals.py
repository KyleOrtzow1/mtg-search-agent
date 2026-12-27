"""Tests for the labelled test searches and the metrics computed from them."""

import json
from pathlib import Path

import httpx
import pytest
from app.search.scorer import Fit
from evals.dataset import TestSearch, load_cards, load_searches
from evals.metrics import measure, summarize


def _search() -> TestSearch:
    return TestSearch(
        id="artifact",
        query="destroy an artifact",
        checks=["Does it destroy an artifact?"],
        does=["Vandalblast", "Shatter"],
        helps=["Gamble"],
        neither=["Shock"],
        better=[("Vandalblast", "Shatter")],
    )


def test_test_searches_load() -> None:
    searches = load_searches()
    assert len(searches) >= 30
    assert all(s.does and s.neither for s in searches)


@pytest.mark.parametrize(
    "change",
    [
        {"helps": ["Shatter"]},  # Labelled twice
        {"better": [("Shock", "Shatter")]},  # Winner doesn't fit the search
        {"typo": []},
    ],
)
def test_bad_labels_are_rejected(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        TestSearch.model_validate(_search().model_dump() | change)


def test_perfect_judgment_scores_full_marks() -> None:
    predicted = {
        "Vandalblast": Fit.does,
        "Shatter": Fit.does,
        "Gamble": Fit.helps,
        "Shock": Fit.neither,
    }
    summary = summarize([measure(_search(), predicted, ["Vandalblast", "Shatter", "Gamble"])])
    assert summary.label_accuracy == 1
    assert summary.fits_kept == 1
    assert summary.others_kept == 0
    assert summary.pairs_right == 1
    assert summary.ndcg == pytest.approx(1)


def test_mistakes_are_counted() -> None:
    predicted = {"Shatter": Fit.does, "Shock": Fit.does}
    result = measure(_search(), predicted, ["Shock", "Shatter"])
    assert result.labels_right == 1
    assert (result.fits_kept, result.fits) == (1, 3)
    assert (result.others_kept, result.others) == (1, 1)
    assert result.pairs_right == 0
    assert result.ndcg < 0.5


def test_pair_is_wrong_when_both_cards_were_dropped() -> None:
    assert measure(_search(), {}, []).pairs_right == 0


async def test_load_cards_fetches_once_then_uses_cache(tmp_path: Path) -> None:
    requests = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        names = [i["name"] for i in json.loads(request.content)["identifiers"]]
        data = [{"id": n, "name": n, "type_line": "Instant"} for n in names]
        return httpx.Response(200, json={"data": data, "not_found": []})

    cache = tmp_path / "cache" / "cards.json"
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        first = await load_cards([_search()], http, cache)
        second = await load_cards([_search()], http, cache)
    assert first == second
    assert set(first) == set(_search().card_names)
    assert requests == 1


async def test_load_cards_names_unknown_cards(tmp_path: Path) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"data": []}))
    async with httpx.AsyncClient(transport=transport) as http:
        with pytest.raises(ValueError, match="Vandalblast"):
            await load_cards([_search()], http, tmp_path / "cards.json")
