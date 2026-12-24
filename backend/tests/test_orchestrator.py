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
from app.config import Settings, get_settings
from app.models.user import User
from app.schemas.card import Card, CardResult
from app.schemas.filters import FilterState
from app.schemas.usage import StageUsage
from app.schemas.websocket import ErrorMessage, ServerMessage
from app.search.decision import SearchDecision
from app.search.evaluator import CardEvaluation
from app.search.orchestrator import SearchOrchestrator
from app.search.query_generator import GeneratedQuery
from sqlalchemy.ext.asyncio import AsyncSession

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ORCH = "app.search.orchestrator"
_TEST_JWT_SECRET_SETTING = "jwt_" + "secret"
_TEST_JWT_SECRET_VALUE = "x" * 32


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


def _stage_usage(
    stage: str,
    model: str = "gpt-5.4",
    prompt: int = 100,
    completion: int = 50,
) -> StageUsage:
    return StageUsage(
        stage_name=stage,  # type: ignore[arg-type]
        model=model,
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=prompt + completion,
        cost_usd=0.0,
        call_count=1,
    )


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {_TEST_JWT_SECRET_SETTING: _TEST_JWT_SECRET_VALUE}
    base.update(overrides)
    return Settings(**base)  # pyright: ignore[reportArgumentType]


def _stop_decision() -> tuple[SearchDecision, StageUsage]:
    return SearchDecision(
        should_continue=False, reasoning="good enough", refinement_hints=[]
    ), _stage_usage("decision")


def _continue_decision() -> tuple[SearchDecision, StageUsage]:
    return SearchDecision(
        should_continue=True,
        reasoning="needs more",
        refinement_hints=["try different tags"],
    ), _stage_usage("decision")


def _generated_query(q: str = "draw spells") -> tuple[GeneratedQuery, StageUsage]:
    return GeneratedQuery(query=q, explanation="test query"), _stage_usage("query_generation")


def _build_orchestrator(
    db: AsyncSession,
    user_id: uuid.UUID,
    cancel_event: asyncio.Event,
    emitted: list[ServerMessage],
    scryfall_mock: Any | None = None,
    settings: Settings | None = None,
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
        settings=settings or get_settings(),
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
        patch(
            f"{_ORCH}.evaluate_batch",
            new=AsyncMock(return_value=(evals, _stage_usage("evaluation", "gpt-5.4-nano"))),
        ),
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
@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        (FilterState(card_types=["Creature"]), "t:creature (t:plant OR o:plant)"),
        (FilterState(), "t:plant OR o:plant"),
    ],
)
async def test_filters_apply_to_every_alternative_in_the_query(
    db_session: AsyncSession, user: User, filters: FilterState, expected: str
) -> None:
    scryfall = _scryfall_returning([])
    generated = _generated_query("t:plant OR o:plant")

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=generated)),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, asyncio.Event(), [], scryfall)
        await orch.run("plants", filters)

    assert scryfall.search.await_args.args[0] == expected


@pytest.mark.asyncio
async def test_loops_completed_increments_correctly(db_session: AsyncSession, user: User) -> None:
    cards = [_card("a")]
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()
    call_count = 0

    async def _decide_side_effect(*_args: Any, **_kwargs: Any) -> tuple[SearchDecision, StageUsage]:
        nonlocal call_count
        call_count += 1
        return _continue_decision() if call_count == 1 else _stop_decision()

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(
            f"{_ORCH}.evaluate_batch",
            new=AsyncMock(return_value=([_eval("a")], _stage_usage("evaluation", "gpt-5.4-nano"))),
        ),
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
        patch(
            f"{_ORCH}.evaluate_batch",
            new=AsyncMock(return_value=([], _stage_usage("evaluation", "gpt-5.4-nano"))),
        ),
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
    eval_mock = AsyncMock(return_value=([], _stage_usage("evaluation", "gpt-5.4-nano")))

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
    eval_mock = AsyncMock(return_value=([], _stage_usage("evaluation", "gpt-5.4-nano")))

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
async def test_llm_error_sets_status_to_error(
    db_session: AsyncSession, user: User, caplog: pytest.LogCaptureFixture
) -> None:
    from app.models.search_session import SearchSession as SearchSessionModel
    from sqlalchemy import select as sa_select

    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()

    with (
        caplog.at_level("ERROR", logger=_ORCH),
        patch(
            "app.search.orchestrator.generate_query",
            new=AsyncMock(side_effect=RuntimeError("OpenAI down")),
        ),
        patch(
            f"{_ORCH}.evaluate_batch",
            new=AsyncMock(return_value=([], _stage_usage("evaluation", "gpt-5.4-nano"))),
        ),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted)
        result = await orch.run("haste creatures", FilterState())

    assert result == []
    types = [m.type for m in emitted]
    assert "error" in types
    assert "cancelled" not in types

    error_msgs = [m for m in emitted if isinstance(m, ErrorMessage)]
    assert len(error_msgs) == 1
    assert error_msgs[0].recoverable is False
    assert error_msgs[0].message == "Search failed due to an internal error. Please try again."
    assert "OpenAI down" not in error_msgs[0].message

    row = await db_session.scalar(
        sa_select(SearchSessionModel).where(SearchSessionModel.user_id == user.id)
    )
    assert row is not None
    assert row.status == "error"
    assert f"search_session_id={row.id}" in caplog.text
    assert f"user_id={user.id}" in caplog.text
    assert "OpenAI down" in caplog.text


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
        patch(
            f"{_ORCH}.evaluate_batch",
            new=AsyncMock(return_value=(perfect_evals, _stage_usage("evaluation", "gpt-5.4-nano"))),
        ),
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
        patch(
            f"{_ORCH}.evaluate_batch",
            new=AsyncMock(return_value=(evals, _stage_usage("evaluation", "gpt-5.4-nano"))),
        ),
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
        patch(
            f"{_ORCH}.evaluate_batch",
            new=AsyncMock(return_value=([], _stage_usage("evaluation", "gpt-5.4-nano"))),
        ),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted, scryfall_mock)
        result = await orch.run("anything", FilterState())

    assert result == []
    error_msgs = [m for m in emitted if m.type == "error"]
    assert len(error_msgs) == 1
    assert error_msgs[0].recoverable is True  # type: ignore[attr-defined]
    assert any(m.type == "search_complete" for m in emitted)


@pytest.mark.asyncio
async def test_usage_accumulated_across_two_loops(db_session: AsyncSession, user: User) -> None:
    """Verify per-loop and per-search usage is accumulated correctly.

    Loop 1: 2 cards in 1 batch, then stop.
    Each stage returns fixed token counts so totals are deterministic.
    """
    cards_loop1 = [_card("x"), _card("y")]
    evals_loop1 = [_eval("x"), _eval("y")]

    query_usage = _stage_usage("query_generation", "gpt-5.4", prompt=200, completion=80)
    eval_usage = _stage_usage("evaluation", "gpt-5.4-nano", prompt=300, completion=120)
    decision_usage = _stage_usage("decision", "gpt-5.4", prompt=150, completion=60)

    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()
    call_count = 0

    async def _decide_two_loops(*_args: Any, **_kwargs: Any) -> tuple[SearchDecision, StageUsage]:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return SearchDecision(
                should_continue=True, reasoning="continue", refinement_hints=[]
            ), decision_usage
        return SearchDecision(
            should_continue=False, reasoning="done", refinement_hints=[]
        ), decision_usage

    with (
        patch(
            f"{_ORCH}.generate_query",
            new=AsyncMock(
                return_value=(GeneratedQuery(query="draw", explanation="test"), query_usage)
            ),
        ),
        patch(f"{_ORCH}.evaluate_batch", new=AsyncMock(return_value=(evals_loop1, eval_usage))),
        patch(f"{_ORCH}.decide", new=AsyncMock(side_effect=_decide_two_loops)),
    ):
        orch = _build_orchestrator(
            db_session, user.id, cancel, emitted, _scryfall_returning(cards_loop1)
        )
        await orch.run("draw spells", FilterState())

    assert orch._loops_completed == 2
    assert len(orch._loop_usages) == 2

    loop1 = orch._loop_usages[0]
    assert loop1.loop_number == 1
    assert loop1.total_prompt_tokens == 200 + 300 + 150
    assert loop1.total_completion_tokens == 80 + 120 + 60

    from app.search.orchestrator import _build_search_usage

    usage = _build_search_usage(orch._loop_usages)
    # Loop 2 sees all cards as cached (same Scryfall mock), so eval is skipped
    # Loop 1: query=200, eval=300, decision=150
    # Loop 2: query=200, eval=0 (cached), decision=150
    assert usage.total_prompt_tokens == (200 + 300 + 150) + (200 + 0 + 150)
    assert usage.total_completion_tokens == (80 + 120 + 60) + (80 + 0 + 60)
    assert len(usage.loops) == 2
    assert set(usage.per_model.keys()) == {"gpt-5.4", "gpt-5.4-nano"}
    # eval only ran in loop 1
    assert usage.per_model["gpt-5.4-nano"].prompt_tokens == 300


@pytest.mark.asyncio
async def test_usage_persisted_to_db(db_session: AsyncSession, user: User) -> None:
    """total_tokens and total_cost_usd are written to the SearchSession row."""
    from app.models.search_session import SearchSession as SearchSessionModel
    from sqlalchemy import select as sa_select

    cards = [_card("a")]
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(
            f"{_ORCH}.evaluate_batch",
            new=AsyncMock(return_value=([_eval("a")], _stage_usage("evaluation", "gpt-5.4-nano"))),
        ),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted, _scryfall_returning(cards))
        await orch.run("draw spells", FilterState())

    row = await db_session.scalar(
        sa_select(SearchSessionModel).where(SearchSessionModel.user_id == user.id)
    )
    assert row is not None
    assert row.total_tokens is not None
    assert row.total_tokens > 0
    assert row.total_cost_usd is not None
    assert row.usage_stats is not None
    assert "loops" in row.usage_stats


@pytest.mark.asyncio
async def test_parallel_batches_aggregated_into_single_eval_stage(
    db_session: AsyncSession, user: User
) -> None:
    """When Scryfall returns more cards than evaluation_batch_size, multiple batches
    run concurrently via asyncio.gather. Their usage must be summed into one eval stage."""
    settings = get_settings()
    batch_size = settings.evaluation_batch_size
    # Create enough cards to produce exactly 2 batches
    n = batch_size + 1
    cards = [_card(str(i)) for i in range(n)]

    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()

    # Each batch call returns distinct token counts so we can verify summation
    batch_call_index = 0

    async def _eval_batch_side_effect(
        batch: list, *_args: Any, **_kwargs: Any
    ) -> tuple[list, StageUsage]:
        nonlocal batch_call_index
        batch_call_index += 1
        batch_evals = [_eval(c.id) for c in batch]
        usage = _stage_usage(
            "evaluation", "gpt-5.4-nano", prompt=100 * batch_call_index, completion=40
        )
        return batch_evals, usage

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(f"{_ORCH}.evaluate_batch", new=AsyncMock(side_effect=_eval_batch_side_effect)),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted, _scryfall_returning(cards))
        await orch.run("test", FilterState())

    assert len(orch._loop_usages) == 1
    eval_stage = orch._loop_usages[0].stages[1]
    assert eval_stage.stage_name == "evaluation"
    # Two batches: prompt 100 + 200 = 300, completion 40 + 40 = 80
    assert eval_stage.prompt_tokens == 300
    assert eval_stage.completion_tokens == 80
    assert eval_stage.call_count == 2


@pytest.mark.asyncio
async def test_evaluation_cap_limits_cards_sent_to_llm(
    db_session: AsyncSession, user: User
) -> None:
    settings = _settings(
        evaluation_batch_size=2,
        evaluation_max_concurrency=100,
        max_evaluated_cards_per_loop=3,
    )
    cards = [_card(str(i)) for i in range(5)]
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()

    async def _eval_batch_side_effect(
        batch: list[Card], *_args: Any, **_kwargs: Any
    ) -> tuple[list[CardEvaluation], StageUsage]:
        return [_eval(c.id) for c in batch], _stage_usage("evaluation", "gpt-5.4-nano")

    eval_mock = AsyncMock(side_effect=_eval_batch_side_effect)

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(f"{_ORCH}.evaluate_batch", new=eval_mock),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(
            db_session,
            user.id,
            cancel,
            emitted,
            _scryfall_returning(cards),
            settings,
        )
        await orch.run("test", FilterState())

    assert eval_mock.await_count == 2
    batch_sizes = [len(call.args[0]) for call in eval_mock.await_args_list]
    assert batch_sizes == [2, 1]
    assert orch._total_evaluated == 3

    scryfall_msg = next(m for m in emitted if m.type == "scryfall_results")
    assert scryfall_msg.total_returned == 5  # type: ignore[attr-defined]
    assert scryfall_msg.new_cards == 3  # type: ignore[attr-defined]
    assert len(scryfall_msg.cards) == 3  # type: ignore[attr-defined]

    complete_msg = next(m for m in emitted if m.type == "evaluation_complete")
    assert complete_msg.stats.total_returned == 5  # type: ignore[attr-defined]
    assert complete_msg.stats.new_cards_evaluated == 3  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_evaluation_batches_respect_concurrency_limit(
    db_session: AsyncSession, user: User
) -> None:
    settings = _settings(
        evaluation_batch_size=1,
        evaluation_max_concurrency=2,
        max_evaluated_cards_per_loop=10,
    )
    cards = [_card(str(i)) for i in range(5)]
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()
    active = 0
    max_active = 0

    async def _eval_batch_side_effect(
        batch: list[Card], *_args: Any, **_kwargs: Any
    ) -> tuple[list[CardEvaluation], StageUsage]:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.01)
        active -= 1
        return [_eval(c.id) for c in batch], _stage_usage("evaluation", "gpt-5.4-nano")

    eval_mock = AsyncMock(side_effect=_eval_batch_side_effect)

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(f"{_ORCH}.evaluate_batch", new=eval_mock),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(
            db_session,
            user.id,
            cancel,
            emitted,
            _scryfall_returning(cards),
            settings,
        )
        await orch.run("test", FilterState())

    assert eval_mock.await_count == 5
    assert max_active == 2


@pytest.mark.asyncio
async def test_eval_stats_persisted_to_db(db_session: AsyncSession, user: User) -> None:
    """Final aggregated EvalStats is written to SearchSession.eval_stats on completion."""
    from app.models.search_session import SearchSession as SearchSessionModel
    from sqlalchemy import select as sa_select

    cards = [_card("a"), _card("b")]
    evals = [_eval("a", power_score=8), _eval("b", power_score=5, relevant=False)]
    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(
            f"{_ORCH}.evaluate_batch",
            new=AsyncMock(return_value=(evals, _stage_usage("evaluation", "gpt-5.4-nano"))),
        ),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted, _scryfall_returning(cards))
        await orch.run("draw spells", FilterState())

    row = await db_session.scalar(
        sa_select(SearchSessionModel).where(SearchSessionModel.user_id == user.id)
    )
    assert row is not None
    assert row.eval_stats is not None
    assert row.eval_stats["total_returned"] == 2
    assert row.eval_stats["new_cards_evaluated"] == 2
    assert row.eval_stats["cache_hit_count"] == 0
    assert row.eval_stats["relevant_count"] == 1
    # Score distribution: a=8 → 7-10 bucket; b is not relevant so excluded
    assert row.eval_stats["score_distribution"]["7-10"] == 1


@pytest.mark.asyncio
async def test_eval_stats_null_when_no_cards_evaluated(
    db_session: AsyncSession, user: User
) -> None:
    """Searches that produce zero results leave eval_stats null."""
    from app.models.search_session import SearchSession as SearchSessionModel
    from sqlalchemy import select as sa_select

    emitted: list[ServerMessage] = []
    cancel = asyncio.Event()

    with (
        patch(f"{_ORCH}.generate_query", new=AsyncMock(return_value=_generated_query())),
        patch(
            f"{_ORCH}.evaluate_batch",
            new=AsyncMock(return_value=([], _stage_usage("evaluation", "gpt-5.4-nano"))),
        ),
        patch(f"{_ORCH}.decide", new=AsyncMock(return_value=_stop_decision())),
    ):
        orch = _build_orchestrator(db_session, user.id, cancel, emitted)
        await orch.run("nothing matches", FilterState())

    row = await db_session.scalar(
        sa_select(SearchSessionModel).where(SearchSessionModel.user_id == user.id)
    )
    assert row is not None
    assert row.eval_stats is None
