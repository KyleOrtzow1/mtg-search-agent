"""Unit tests for SearchOrchestrator.

LLM and Scryfall calls are mocked at the function level so the orchestrator's
loop logic can be tested without any network I/O.
"""

import asyncio
import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from app.config import get_settings
from app.models.user import User
from app.schemas.card import Card, CardResult
from app.schemas.filters import FilterState
from app.schemas.websocket import ServerMessage
from app.search.decision import SearchDecision
from app.search.evaluator import CardEvaluation
from app.search.orchestrator import SearchOrchestrator
from app.search.query_generator import GeneratedQuery
from sqlalchemy.ext.asyncio import AsyncSession

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ORCH = "app.search.orchestrator"


def _card(id: str) -> Card:
    return Card(
        id=id,
        name=f"Card {id}",
        mana_cost="",
        type_line="Creature",
        oracle_text="",
        colors=["G"],
        color_identity=["G"],
        cmc=3.0,
        image_uris=None,
    )


def _card_result(id: str, power_score: int = 7, relevant: bool = True) -> CardResult:
    return CardResult(
        id=id,
        name=f"Card {id}",
        mana_cost="",
        type_line="Creature",
        oracle_text="",
        colors=["G"],
        color_identity=["G"],
        cmc=3.0,
        image_uris=None,
        power_score=power_score,
        relevant=relevant,
        reasoning="test",
    )


def _eval(card_id: str, power_score: int = 7, relevant: bool = True) -> CardEvaluation:
    return CardEvaluation(
        card_id=card_id,
        card_name=f"Card {card_id}",
        relevant=relevant,
        power_score=power_score,
        reasoning="test",
    )


def _stop_decision() -> SearchDecision:
    return SearchDecision(should_continue=False, reasoning="good enough", refinement_hints=[])


def _continue_decision() -> SearchDecision:
    return SearchDecision(
        should_continue=True,
        reasoning="needs more",
        refinement_hints=["try different tags"],
    )


def _generated_query(q: str = "draw spells") -> GeneratedQuery:
    return GeneratedQuery(query=q, explanation="test query")


def _build_orchestrator(
    db: AsyncSession,
    user_id: uuid.UUID,
    cancel_event: asyncio.Event,
    emitted: list[ServerMessage],
    scryfall_mock: Any | None = None,
) -> SearchOrchestrator:
    """Build an orchestrator with controllable Scryfall mock."""
    if scryfall_mock is None:
        scryfall_mock = MagicMock()
        scryfall_mock.search = AsyncMock(return_value=[])

    async def _collect(msg: ServerMessage) -> None:
        emitted.append(msg)

    return SearchOrchestrator(
        scryfall_client=scryfall_mock,
        openai_client=MagicMock(),
        db=db,
        user_id=user_id,
        cancel_event=cancel_event,
        event_callback=_collect,
        tags=["ramp", "removal", "draw"],
        settings=get_settings(),
    )


def _scryfall_returning(cards: list[Card]) -> Any:
    mock = MagicMock()
    mock.search = AsyncMock(return_value=cards)
    return mock


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def user(db_session: AsyncSession) -> User:
    u = User(google_sub="test-sub", email="test@test.com", name="Tester")
    db_session.add(u)
    await db_session.commit()
    return u


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_single_loop_stop_returns_top_cards(db_session: AsyncSession, user: User) -> None:
    cards = [_card("a"), _card("b")]
    evals = [_eval("a", power_score=8), _eval("b", power_score=5, relevant=False)]
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(f"{_ORCH}.evaluate_batch", new=AsyncMock(return_value=evals)),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted, _scryfall_returning(cards))
        result = await orch.run("draw spells", FilterState())

    assert len(result) == 1
    assert result[0].id == "a"
    assert result[0].power_score == 8

    types = [m.type for m in emitted]
    assert "search_started" in types
    assert "loop_started" in types
    assert "search_complete" in types


@pytest.mark.asyncio
async def test_loops_completed_increments_correctly(db_session: AsyncSession, user: User) -> None:
    cards = [_card("a")]
    evals = [_eval("a")]
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()
    call_count = 0

    async def _decide_side_effect(*_args: Any, **_kwargs: Any) -> SearchDecision:
        nonlocal call_count
        call_count += 1
        return _continue_decision() if call_count == 1 else _stop_decision()

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(f"{_ORCH}.evaluate_batch", new=AsyncMock(return_value=evals)),
        patch(f"{_ORCH}.decide", new=AsyncMock(side_effect=_decide_side_effect)),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted, _scryfall_returning(cards))
        await orch.run("ramp spells", FilterState())

    assert orch._loops_completed == 2


@pytest.mark.asyncio
async def test_cancel_before_first_loop(db_session: AsyncSession, user: User) -> None:
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()
    cancel.set()  # already cancelled

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(f"{_ORCH}.evaluate_batch", new=AsyncMock(return_value=[])),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted)
        result = await orch.run("removal", FilterState())

    assert result == []
    types = [m.type for m in emitted]
    assert "cancelled" in types
    assert "search_complete" not in types


@pytest.mark.asyncio
async def test_scryfall_returns_empty_no_evaluation_called(
    db_session: AsyncSession, user: User
) -> None:
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()
    eval_mock = AsyncMock(return_value=[])

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(f"{_ORCH}.evaluate_batch", new=eval_mock),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted)
        await orch.run("tokens", FilterState())

    eval_mock.assert_not_called()


@pytest.mark.asyncio
async def test_cached_cards_not_re_evaluated(db_session: AsyncSession, user: User) -> None:
    card = _card("cached-id")
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()
    eval_mock = AsyncMock(return_value=[])

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(f"{_ORCH}.evaluate_batch", new=eval_mock),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(
            db_session, user.id, cancel, emitted, _scryfall_returning([card])
        )
        orch._cache["cached-id"] = _card_result("cached-id")
        await orch.run("creatures", FilterState())

    eval_mock.assert_not_called()


@pytest.mark.asyncio
async def test_llm_error_sets_status_to_error(db_session: AsyncSession, user: User) -> None:
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()

    with (
        patch(
            "app.search.orchestrator.generate_query",
            new=AsyncMock(side_effect=RuntimeError("OpenAI down")),
        ),
        patch(f"{_ORCH}.evaluate_batch", new=AsyncMock(return_value=[])),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted)
        result = await orch.run("haste creatures", FilterState())

    assert result == []
    types = [m.type for m in emitted]
    assert "error" in types
    assert "cancelled" not in types


@pytest.mark.asyncio
async def test_compute_top_cards_always_includes_perfect_scores(
    db_session: AsyncSession, user: User
) -> None:
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()
    settings = get_settings()

    n_perfect = settings.top_cards_to_display + 3
    cards = [_card(str(i)) for i in range(n_perfect)]
    perfect_evals = [_eval(str(i), power_score=10) for i in range(n_perfect)]

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(f"{_ORCH}.evaluate_batch", new=AsyncMock(return_value=perfect_evals)),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted, _scryfall_returning(cards))
        result = await orch.run("best cards", FilterState())

    assert len(result) == n_perfect
    assert all(r.power_score == 10 for r in result)


@pytest.mark.asyncio
async def test_compute_top_cards_fills_up_to_display_limit(
    db_session: AsyncSession, user: User
) -> None:
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()
    settings = get_settings()

    n = settings.top_cards_to_display + 5
    cards = [_card(str(i)) for i in range(n)]
    evals = [_eval(str(i), power_score=5) for i in range(n)]

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(f"{_ORCH}.evaluate_batch", new=AsyncMock(return_value=evals)),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted, _scryfall_returning(cards))
        result = await orch.run("mid cards", FilterState())

    assert len(result) == settings.top_cards_to_display


@pytest.mark.asyncio
async def test_scryfall_error_emits_recoverable_error_and_breaks(
    db_session: AsyncSession, user: User
) -> None:
    from app.scryfall.exceptions import ScryfallError

    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()

    scryfall_mock = MagicMock()
    scryfall_mock.search = AsyncMock(side_effect=ScryfallError("Scryfall down"))

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(f"{_ORCH}.evaluate_batch", new=AsyncMock(return_value=[])),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted, scryfall_mock)
        result = await orch.run("anything", FilterState())

    assert result == []
    error_msgs = [m for m in emitted if m.type == "error"]
    assert len(error_msgs) == 1
    assert error_msgs[0].recoverable is True  # type: ignore[attr-defined]
    assert any(m.type == "search_complete" for m in emitted)
