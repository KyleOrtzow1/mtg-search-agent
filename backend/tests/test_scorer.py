"""Tests for the decision client and the card scorer, against a fake /decisions endpoint."""

import json
import re
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from app.config import Settings
from app.schemas.card import Card, CardFace
from app.search.decision_client import DecisionClient, DecisionError, Question
from app.search.scorer import (
    CardScore,
    Fit,
    describe_card,
    order_by_fit,
    rank_finalists,
    score_cards,
)

_TEST_JWT_SECRET_SETTING = "jwt_" + "secret"


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        _TEST_JWT_SECRET_SETTING: "x" * 32,
        "decision_model": "typesafe/jev-1.16",
        "model_retry_backoff_seconds": 0,
    }
    return Settings(**(base | overrides))  # pyright: ignore[reportArgumentType]


def _card(name: str, **overrides: object) -> Card:
    fields: dict[str, object] = {
        "id": f"id-{name}",
        "name": name,
        "mana_cost": "{R}",
        "type_line": "Instant",
        "oracle_text": f"{name} text.",
        "colors": ["R"],
        "color_identity": ["R"],
        "cmc": 1.0,
    }
    return Card.model_validate(fields | overrides)


def _score(name: str, does: float, helps: float = 0.0) -> CardScore:
    return CardScore(card=_card(name), does=does, helps=helps, neither=1 - does - helps)


def _client(handler: Callable[[httpx.Request], httpx.Response], settings: Settings) -> Any:
    return DecisionClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)), settings)


def _choice(probabilities: dict[str, float]) -> dict[str, Any]:
    return {
        "type": "choice",
        "choice": max(probabilities, key=lambda k: probabilities[k]),
        "probabilities": probabilities,
    }


def _ok(answers: dict[str, Any], **usage: float) -> httpx.Response:
    return httpx.Response(200, json={"answers": answers, "usage": {"input_tokens": 1000} | usage})


class FakeJudge:
    """Answers from fixed fits and a fixed strength order, and records each request."""

    def __init__(self, fits: dict[str, str], strength: dict[str, int] | None = None) -> None:
        self.fits = fits
        self.strength = strength or {}
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        return _ok({name: self._answer(q) for name, q in body["questions"].items()})

    def _answer(self, question: dict[str, Any]) -> dict[str, Any]:
        names = re.findall(r"Card \d+ \((.+?)\)", json.dumps(question))
        if question["type"] == "noul":
            return {"type": "noul", "noul": 0.7}
        if len(names) == 2:
            first, second = (self.strength[n] for n in names)
            winner = "first" if first > second else "second"
            loser = "second" if winner == "first" else "first"
            return _choice({winner: 0.9, loser: 0.1, "same": 0.0})
        chosen = self.fits[names[0]]
        rest = [f.value for f in Fit if f.value != chosen]
        return _choice({chosen: 0.8, rest[0]: 0.1, rest[1]: 0.1})


async def test_client_sends_request_and_reads_answers() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(
            {
                "b": _choice({"x": 0.25, "y": 0.75}),
                "a": {"type": "noul", "noul": 0.9},
                "c": {"type": "refusal"},
            },
            cost=0.5,
        )

    settings = _settings(decision_api_key="k")
    response = await _client(handler, settings).ask(
        "input",
        [
            Question("a", "A?"),
            Question("b", "B?", (("x", "is x"), ("y", "is y"))),
            Question("c", "C?"),
            Question("never answered", "D?"),
        ],
    )

    assert str(seen[0].url) == "https://openrouter.ai/api/v1/decisions"
    body = json.loads(seen[0].content)
    assert body["state"] == "input"
    assert body["questions"]["a"] == {"type": "noul", "instructions": "A?"}
    assert body["questions"]["b"] == {
        "type": "choice",
        "instructions": "B?",
        "criteria": {"x": "is x", "y": "is y"},
    }
    assert seen[0].headers["authorization"] == "Bearer k"
    assert response.answers == {"a": {"yes": 0.9}, "b": {"x": 0.25, "y": 0.75}}
    assert response.usage.cost_usd == 0.5


async def test_client_can_use_fal() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok({"a": {"type": "noul", "noul": 1}}, input_tokens=1_000_000)

    settings = _settings(decision_provider="fal", decision_api_key="k")
    response = await _client(handler, settings).ask("i", [Question("a", "?")])

    assert str(seen[0].url) == "https://fal.run/openrouter/router/decisions"
    assert seen[0].headers["authorization"] == "Key k"
    # No cost in the response, so it comes from the pricing table.
    assert response.usage.cost_usd == pytest.approx(0.021)


async def test_client_accepts_a_choice_without_probabilities() -> None:
    question = Question("a", "?", (("x", ""), ("y", "")))
    response = await _client(
        lambda _: _ok({"a": {"type": "choice", "choice": "y"}}), _settings()
    ).ask("i", [question])
    assert response.answers["a"] == {"x": 0.0, "y": 1.0}


async def test_client_retries_rate_limit_then_succeeds() -> None:
    replies = [
        httpx.Response(429, headers={"retry-after": "0"}),
        _ok({"a": {"type": "noul", "noul": 1}}),
    ]
    response = await _client(lambda _: replies.pop(0), _settings()).ask("i", [Question("a", "?")])
    assert response.answers["a"]["yes"] == 1


async def test_client_does_not_retry_bad_request() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(400, text="unsupported question")

    with pytest.raises(DecisionError, match="400: unsupported question"):
        await _client(handler, _settings()).ask("i", [Question("a", "?")])
    assert calls == 1


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"answers": None},
        {"answers": {"a": {"type": "noul"}}},
        {"answers": {"a": None}},
        [],
    ],
)
async def test_client_rejects_unreadable_response(body: object) -> None:
    with pytest.raises(DecisionError, match="Unreadable"):
        await _client(lambda _: httpx.Response(200, json=body), _settings()).ask(
            "i", [Question("a", "?")]
        )


async def test_client_reports_network_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(DecisionError, match="ConnectError"):
        await _client(handler, _settings()).ask("i", [Question("a", "?")])


def test_describe_card_shows_both_faces() -> None:
    card = _card(
        "Front // Back",
        oracle_text="",
        card_faces=[
            CardFace(name="Front", mana_cost="{R}", type_line="Instant", oracle_text="Deal 1."),
            CardFace(name="Back", type_line="Land", oracle_text="Add {R}."),
        ],
    )
    text = describe_card(card)
    assert "Deal 1." in text
    assert "Back | no mana cost | Land | Add {R}." in text


async def test_score_cards_labels_each_card_and_reads_checks() -> None:
    fits = {"Shatter": "does", "Gamble": "helps", "Shock": "neither"}
    judge = FakeJudge(fits)
    settings = _settings()

    result = await score_cards(
        "destroy an artifact",
        [_card(n) for n in fits],
        ["Does it destroy an artifact?"],
        _client(judge, settings),
        settings,
    )

    assert {s.card.name: s.fit.value for s in result.scores} == fits
    assert result.scores[0].checks == {"Does it destroy an artifact?": 0.7}
    assert result.unscored == []
    assert result.usage.call_count == 1
    assert 'Search: "destroy an artifact"' in judge.requests[0]["state"]


async def test_score_cards_splits_batches_to_respect_question_limit() -> None:
    cards = [_card(f"Card{i}") for i in range(5)]
    judge = FakeJudge({c.name: "does" for c in cards})
    settings = _settings(decision_cards_per_call=20, decision_max_questions_per_call=6)

    result = await score_cards("q", cards, ["a?", "b?"], _client(judge, settings), settings)

    assert [len(r["questions"]) for r in judge.requests] == [6, 6, 3]
    assert [s.card.name for s in result.scores] == [c.name for c in cards]


async def test_score_cards_reports_cards_it_could_not_judge() -> None:
    good = FakeJudge({"A": "does", "B": "does"})

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400) if b"(B)" in request.content else good(request)

    settings = _settings(decision_cards_per_call=1)
    result = await score_cards(
        "q", [_card("A"), _card("B")], [], _client(handler, settings), settings
    )
    assert [s.card.name for s in result.scores] == ["A"]
    assert [c.name for c in result.unscored] == ["B"]


async def test_score_cards_with_no_cards_makes_no_calls() -> None:
    judge = FakeJudge({})
    settings = _settings()
    result = await score_cards("q", [], [], _client(judge, settings), settings)
    assert result.scores == []
    assert judge.requests == []


async def test_too_many_checks_is_an_error() -> None:
    settings = _settings(decision_max_questions_per_call=2)
    with pytest.raises(ValueError, match="Too many checks"):
        await score_cards("q", [_card("A")], ["a", "b"], _client(FakeJudge({}), settings), settings)


def test_fit_prefers_keeping_a_card_when_doing_and_helping_split_the_vote() -> None:
    assert _score("A", does=0.3, helps=0.3).fit is Fit.does
    assert _score("B", does=0.2, helps=0.35).fit is Fit.helps
    assert _score("C", does=0.2, helps=0.2).fit is Fit.neither


def test_order_by_fit_drops_cards_that_do_not_fit() -> None:
    scores = [_score("No", 0.1), _score("Helper", 0.1, 0.8), _score("Doer", 0.6)]
    assert [s.card.name for s in order_by_fit(scores, True)] == ["Doer", "Helper"]


async def test_a_card_that_may_not_do_the_job_cannot_win_on_strength() -> None:
    settings = _settings()
    judge = FakeJudge({}, {"Unsure": 9, "Sure": 2, "Weak": 1})
    scores = [_score("Unsure", 0.45, 0.2), _score("Sure", 0.95), _score("Weak", 0.95)]
    result = await rank_finalists("q", scores, _client(judge, settings), settings)
    assert [s.card.name for s in result.ranked] == ["Sure", "Unsure", "Weak"]


async def test_better_card_beats_slightly_higher_fit() -> None:
    settings = _settings()
    judge = FakeJudge({}, {"Shatter": 1, "Vandalblast": 3, "Smash": 2})
    scores = [_score("Shatter", 0.99), _score("Vandalblast", 0.95), _score("Smash", 0.97)]

    result = await rank_finalists("q", scores, _client(judge, settings), settings)

    assert [s.card.name for s in result.ranked] == ["Vandalblast", "Smash", "Shatter"]
    assert result.comparison_complete


@pytest.mark.parametrize(
    ("does_first", "expected"),
    [(True, ["Clunky", "Great helper"]), (False, ["Great helper", "Clunky"])],
)
async def test_helper_rule_can_be_switched(does_first: bool, expected: list[str]) -> None:
    settings = _settings(ranking_does_before_helps=does_first)
    judge = FakeJudge({}, {"Great helper": 9, "Clunky": 1})
    scores = [_score("Great helper", 0.0, 1.0), _score("Clunky", 0.9)]
    result = await rank_finalists("q", scores, _client(judge, settings), settings)
    assert [s.card.name for s in result.ranked] == expected


async def test_failed_comparison_falls_back_to_fit() -> None:
    settings = _settings()
    scores = [_score("Low", 0.6), _score("High", 0.9)]
    result = await rank_finalists(
        "q", scores, _client(lambda _: httpx.Response(400), settings), settings
    )
    assert [s.card.name for s in result.ranked] == ["High", "Low"]
    assert not result.comparison_complete


async def test_only_finalists_are_compared() -> None:
    settings = _settings(ranking_finalists=2)
    judge = FakeJudge({}, {"A": 1, "B": 2, "C": 3})
    scores = [_score("A", 0.9), _score("B", 0.8), _score("C", 0.7)]
    result = await rank_finalists("q", scores, _client(judge, settings), settings)
    assert [s.card.name for s in result.ranked] == ["B", "A"]
    assert len(judge.requests[0]["questions"]) == 1
