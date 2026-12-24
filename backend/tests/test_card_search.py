"""Tests for the card search loop, with a fake writing model and a fake judge."""

import asyncio
import json
import re
from collections.abc import Callable
from typing import Any

import httpx
import numpy as np
import pytest
from app.cards.files import CardRecord, TagRecord
from app.cards.index import CardIndex
from app.config import Settings
from app.schemas.card import Card
from app.schemas.filters import FilterState
from app.schemas.websocket import ServerMessage
from app.search.card_search import CardSearch
from app.search.decision_client import DecisionClient, DecisionError
from app.search.writer import SearchWriter, list_tags

_TEST_JWT_SECRET_SETTING = "jwt_" + "secret"


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        _TEST_JWT_SECRET_SETTING: "x" * 32,
        "decision_api_key": "k",
        "model_retry_backoff_seconds": 0,
        "model_max_retries": 0,
        "card_search_judge_all_limit": 0,
        "card_search_planned_cards": 4,
        "card_search_round_cards": 4,
        "card_search_top_size": 3,
        "card_search_spot_check_cards": 0,
        "ranking_second_look": 0,
    }
    return Settings(**(base | overrides))  # pyright: ignore[reportArgumentType]


def _index(names: list[str], text: str = "Draw a card.") -> CardIndex:
    records = [
        CardRecord(
            f"o-{n}",
            Card(
                id=n,
                name=n,
                type_line="Instant",
                oracle_text=text,
                colors=[],
                color_identity=[],
                cmc=1,
            ),
            ["commander"],
            [],
        )
        for n in names
    ]
    return CardIndex(records, [TagRecord("draw", "", [f"o-{n}" for n in names[:3]])], None)


def _angle(**overrides: Any) -> dict[str, Any]:
    return {
        "name": "Angle",
        "meaning": "",
        "wordings": [],
        "tags": [],
        "cards": [],
        "types": [],
        "max_mana_value": None,
        "min_power": None,
        "min_toughness": None,
    } | overrides


class FakeModels:
    """Good cards are named Good<strength>, helpers Help<strength>. Anything else is no fit."""

    def __init__(self, plans: list[list[dict[str, Any]]]) -> None:
        self.plans = plans
        self.prompts: list[str] = []
        self.routing: list[dict[str, Any]] = []
        self.judged: list[str] = []
        self.judge_works = True
        self.reasons_work = True

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if request.url.path.endswith("/decisions"):
            return self._decide(body["questions"])
        prompt = body["messages"][1]["content"]
        self.prompts.append(prompt)
        self.routing.append(body["provider"])
        if "[Card 1]" in prompt:
            if not self.reasons_work:
                return httpx.Response(500)
            count = prompt.count("[Card ")
            reply: dict[str, Any] = {
                "reasons": [{"number": i, "reason": f"Reason {i}"} for i in range(1, count + 2)]
            }
        elif "Focus: Cards that do it in unusual" in prompt or "Focus: Kinds of" in prompt:
            reply = {"angles": []}  # `plans` holds the replies to the other focus
        elif self.plans:
            reply = {"angles": self.plans.pop(0)}
        else:
            return httpx.Response(500)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": f"```json\n{json.dumps(reply)}\n```"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.001},
            },
        )

    def _decide(self, questions: dict[str, Any]) -> httpx.Response:
        if not self.judge_works:
            return httpx.Response(400)
        answers = {k: self._answer(k, json.dumps(q)) for k, q in questions.items()}
        return httpx.Response(
            200, json={"answers": answers, "usage": {"input_tokens": 100, "cost": 0.01}}
        )

    def _answer(self, key: str, text: str) -> dict[str, Any]:
        names = re.findall(r"Card \d+ \((\w+)\)", text)
        strengths = [int(re.sub(r"\D", "", n) or 0) for n in names]
        if key.endswith("_fit"):
            self.judged.append(names[0])
            chosen = "neither"
            if names[0].startswith("Good"):
                chosen = "does"
            elif names[0].startswith("Help"):
                chosen = "helps"
            probabilities = {chosen: 1.0}
        elif key.endswith("_quality"):
            probabilities = {"best": strengths[0] / 10, "poor": 1 - strengths[0] / 10}
        else:
            probabilities = {"first" if strengths[0] > strengths[1] else "second": 1.0}
        return {"type": "choice", "choice": "", "probabilities": probabilities}


def _search(
    models: FakeModels,
    index: CardIndex,
    settings: Settings,
    emit: Callable[[ServerMessage], None] | None = None,
) -> tuple[CardSearch, list[ServerMessage]]:
    messages: list[ServerMessage] = []

    async def _emit(message: ServerMessage) -> None:
        messages.append(message)
        if emit is not None:
            emit(message)

    http = httpx.AsyncClient(transport=httpx.MockTransport(models))
    search = CardSearch(
        index=index,
        judge=DecisionClient(http, settings),
        ranker=DecisionClient(http, settings, settings.ranking_model),
        writer=SearchWriter(http, settings, list_tags(index.tag_sizes())),
        settings=settings,
        emit=_emit,
        cancel_event=asyncio.Event(),
    )
    return search, messages


def _types(messages: list[ServerMessage]) -> list[str]:
    return [m.type for m in messages]


async def test_keeps_looking_until_the_top_stops_changing() -> None:
    index = _index(["Good1", "Good2", "Good3", "Bad1", "Good8", "Good9", "Help9", "Bad2"], "")
    models = FakeModels(
        [
            [_angle(cards=["Good1", "Good2", "Good3", "Bad1"])],
            [_angle(name="Second", cards=["Good8", "Good9"])],
            [_angle(name="Third", cards=["Help9", "Bad2"])],
            [_angle(name="Never asked for")],
        ]
    )
    search, messages = _search(models, index, _settings())

    top = await search.run("draw cards", FilterState())

    assert [c.name for c in top] == ["Good9", "Good8", "Good3", "Good2", "Good1", "Help9"]
    assert search.rounds_completed == 3
    points = [c.power_score for c in top]
    assert points == sorted(points, reverse=True)
    assert top[0].reasoning == "Reason 1"
    assert _types(messages)[-1] == "search_complete"
    # The second plan is written after seeing real cards, good and bad.
    rethink = next(p for p in models.prompts if "Best cards so far" in p)
    assert "Good3" in rethink
    assert "Bad1" in rethink
    assert sorted(models.judged) == sorted(set(models.judged))


async def test_stops_at_the_round_limit() -> None:
    index = _index(["Bad1", "Bad2", "Bad3", "Good1", "Good2", "Good3"], "")
    plans = [[_angle(cards=[n])] for n in ("Good1", "Good2", "Good3")]
    search, messages = _search(FakeModels(plans), index, _settings(card_search_max_rounds=2))
    top = await search.run("q", FilterState())
    assert [c.name for c in top] == ["Good2", "Good1"]
    assert search.rounds_completed == 2
    assert "decision" in _types(messages)


async def test_small_pool_is_judged_completely_without_a_plan() -> None:
    models = FakeModels([])
    search, _ = _search(models, _index(["Good1", "Bad1"]), _settings(card_search_judge_all_limit=5))
    top = await search.run("q", FilterState())
    assert [c.name for c in top] == ["Good1"]
    assert sorted(models.judged) == ["Bad1", "Good1"]
    assert search.rounds_completed == 1


async def test_spot_check_restarts_a_search_that_looked_in_the_wrong_place() -> None:
    index = _index(["Good1", "Good9", "Bad1"], "")
    models = FakeModels(
        [
            [_angle(cards=["Good1"])],
            [_angle(name="Second", cards=["Bad1"])],
            [_angle(name="Third")],
        ]
    )
    search, _ = _search(models, index, _settings(card_search_spot_check_cards=10))
    top = await search.run("q", FilterState())
    assert [c.name for c in top] == ["Good9", "Good1"]


async def test_searches_the_players_words_when_the_plan_fails() -> None:
    models = FakeModels([])
    search, _ = _search(models, _index(["Good5", "Bad1"]), _settings())
    top = await search.run("draw a card", FilterState())
    assert [c.name for c in top] == ["Good5"]


async def test_missing_reasons_do_not_break_the_search() -> None:
    models = FakeModels([[_angle(cards=["Good5", "Help5"])]])
    models.reasons_work = False
    search, messages = _search(models, _index(["Good5", "Help5"], ""), _settings())
    top = await search.run("q", FilterState())
    assert [c.reasoning for c in top] == ["Does what you asked.", "Helps you do it."]
    assert _types(messages)[-1] == "search_complete"


async def test_fails_when_no_card_can_be_judged() -> None:
    models = FakeModels([[_angle(cards=["Good5"])]])
    models.judge_works = False
    search, _ = _search(models, _index(["Good5"], ""), _settings())
    with pytest.raises(DecisionError):
        await search.run("q", FilterState())
    assert search.loop_usages[0].total_cost_usd == pytest.approx(0.002)


async def test_cancel_keeps_what_was_found() -> None:
    models = FakeModels([[_angle(cards=["Good1", "Good2"])], [_angle(cards=["Good3"])]])
    settings = _settings()
    index = _index(["Good1", "Good2", "Good3"], "")

    def cancel_after_first_round(message: ServerMessage) -> None:
        if message.type == "evaluation_complete":
            search.cancel_event.set()

    search, messages = _search(models, index, settings, cancel_after_first_round)
    top = await search.run("q", FilterState())

    assert [c.name for c in top] == ["Good2", "Good1"]
    assert "search_complete" not in _types(messages)
    assert "Good3" not in models.judged


async def test_costs_are_recorded_per_round() -> None:
    models = FakeModels([[_angle(cards=["Good1"])], [_angle(cards=["Good2"])]])
    index = _index(["Good1", "Good2"], "")
    search, _ = _search(models, index, _settings(card_search_max_rounds=2))
    await search.run("q", FilterState())
    writing, judging, rating = search.loop_usages[0].stages
    assert (writing.call_count, writing.cost_usd) == (2, pytest.approx(0.002))
    assert (judging.call_count, judging.cost_usd) == (1, pytest.approx(0.01))
    assert (rating.call_count, rating.cost_usd) == (1, pytest.approx(0.01))
    assert len(search.loop_usages) == 2


async def test_searches_by_meaning_when_cards_have_vectors() -> None:
    settings = _settings(embedding_dimensions=2, card_search_max_rounds=1)
    index = _index(["Good1", "Bad1"], "")
    index.vectors = np.array([[1, 0], [-1, 0]], np.float32)
    models = FakeModels([[_angle(meaning="like a good card")]])

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/embeddings"):
            count = len(json.loads(request.content)["input"])
            rows = [{"index": i, "embedding": [2.0, 0.0]} for i in range(count)]
            return httpx.Response(200, json={"data": rows})
        return models(request)

    search, _ = _search(models, index, settings)
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    search.writer.http = http
    top = await search.run("zzz", FilterState())
    assert [c.name for c in top] == ["Good1"]
    assert models.judged == ["Good1"]


@pytest.mark.parametrize("routing", ["fastest", "balanced"])
async def test_writer_uses_the_fastest_affordable_host_and_reports_time(routing: str) -> None:
    models = FakeModels([[_angle(cards=["Good1"])]])
    settings = _settings(card_search_max_rounds=1, writer_routing=routing)
    search, _ = _search(models, _index(["Good1"], ""), settings)
    await search.run("q", FilterState())

    provider = models.routing[0]
    assert provider["require_parameters"] is True
    assert provider.get("sort") == ("throughput" if routing == "fastest" else None)
    assert ("max_price" in provider) is (routing == "fastest")
    steps = [step for step, _ in search.timings]
    assert "writing (in background)" in steps
    assert steps[-3:] == ["round 1 judge", "final order", "reasons"]
    assert [c.output_tokens for c in search.writer.calls] == [5, 5, 5]


async def test_keeps_judging_cards_like_the_winners_while_ideas_are_written() -> None:
    index = _index([f"Good{i}" for i in range(1, 8)] + [f"Bad{i}" for i in range(20)], "")
    for card in index.cards[:7]:
        card.oracle_text = "Sacrifice a creature: Scry 1."
    index = CardIndex([CardRecord(c.id, c, ["commander"], []) for c in index.cards], [], None)
    models = FakeModels([[_angle(name="Late idea")], [_angle(name="Later idea")]])
    judged_before_ideas: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/chat/completions") and not judged_before_ideas:
            await asyncio.sleep(0.05)
            judged_before_ideas.extend(models.judged)
        return models(request)

    settings = _settings(card_search_round_cards=2)
    search, _ = _search(models, index, settings)
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    search.writer.http = http
    search.judge = search.ranker = DecisionClient(http, settings)
    top = await search.run("sacrifice", FilterState())

    assert len(judged_before_ideas) > 2
    assert all(n.startswith("Good") for n in judged_before_ideas)
    assert len(top) == 7


async def test_one_failed_focus_does_not_lose_the_other() -> None:
    models = FakeModels([[_angle(cards=["Good1"])]])

    def handler(request: httpx.Request) -> httpx.Response:
        if b"Focus: Cards that do it in unusual" in request.content:
            return httpx.Response(500)
        return models(request)

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    angles = await SearchWriter(http, _settings(), []).plan("q", FilterState())
    assert [a.cards for a in angles] == [["Good1"]]


async def test_a_second_model_can_rate_and_rank() -> None:
    models = FakeModels([[_angle(cards=["Good1", "Good2"])]])
    settings = _settings(
        card_search_max_rounds=1,
        ranking_second_look=10,
        decision_model="cheap",
        ranking_model="careful",
    )
    asked: dict[str, set[str]] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if request.url.path.endswith("/decisions"):
            kinds = {"fit" if q.endswith("_fit") else "rank" for q in body["questions"]}
            asked.setdefault(body["model"], set()).update(kinds)
        return models(request)

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    search, _ = _search(models, _index(["Good1", "Good2"], ""), settings)
    search.judge = DecisionClient(http, settings)
    search.ranker = DecisionClient(http, settings, settings.ranking_model)
    await search.run("q", FilterState())

    assert asked == {"cheap": {"fit"}, "careful": {"fit", "rank"}}
    assert {s.model for s in search.loop_usages[0].stages} == {
        settings.writer_model,
        "cheap",
        "careful",
    }


async def test_the_ranking_model_can_reject_what_the_judge_let_in() -> None:
    models = FakeModels([[_angle(cards=["Good1", "Good2"])]])
    settings = _settings(card_search_max_rounds=1, ranking_second_look=10)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/decisions"):
            body = json.loads(request.content)
            if body["model"] == settings.ranking_model:
                # The careful model says that Good2 doesn't fit after all.
                body = json.loads(request.content.replace(b"(Good2)", b"(Bad2)"))
                request = httpx.Request("POST", request.url, json=body)
        return models(request)

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    search, _ = _search(models, _index(["Good1", "Good2"], ""), settings)
    search.judge = DecisionClient(http, settings)
    search.ranker = DecisionClient(http, settings, settings.ranking_model)
    top = await search.run("q", FilterState())

    assert [c.name for c in top] == ["Good1"]
    assert {r.name: r.relevant for r in search.results.values()} == {"Good1": True, "Good2": False}
