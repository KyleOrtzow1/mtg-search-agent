"""Tests for SearchOrchestrator: what a search saves and tells the visitor.

The loop itself is covered in test_card_search.py.
"""

import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from app.cards.index import CardIndex
from app.cards.store import CardsUnavailableError
from app.config import get_settings
from app.models.search_result import SearchResult
from app.models.search_session import SearchSession
from app.models.user import User
from app.schemas.card import CardResult
from app.schemas.filters import FilterState
from app.schemas.usage import LoopUsage, StageUsage
from app.schemas.websocket import CancelledMessage, ErrorMessage, ServerMessage
from app.search.card_search import CardSearch
from app.search.orchestrator import SearchOrchestrator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def _card_result(id: str) -> CardResult:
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
        power_score=7,
        relevant=True,
        reasoning="test",
    )


def _loop_usage(number: int) -> LoopUsage:
    stage = StageUsage(
        stage_name="evaluation",
        model="judge",
        prompt_tokens=100,
        completion_tokens=0,
        total_tokens=100,
        cost_usd=0.01,
        call_count=1,
    )
    return LoopUsage(
        loop_number=number,
        stages=[stage],
        total_prompt_tokens=100,
        total_completion_tokens=0,
        total_tokens=100,
        total_cost_usd=0.01,
    )


@pytest_asyncio.fixture
async def user(db_session: AsyncSession) -> User:
    u = User(google_sub="test-sub", email="test@test.com", name="Tester")
    db_session.add(u)
    await db_session.commit()
    return u


@pytest.fixture
def emitted() -> list[ServerMessage]:
    return []


@pytest.fixture
def cancel_event() -> asyncio.Event:
    return asyncio.Event()


@pytest.fixture
def card_store() -> MagicMock:
    return MagicMock(get=AsyncMock(return_value=CardIndex([], [], None)))


@pytest.fixture
def orchestrator(
    db_session: AsyncSession,
    user: User,
    emitted: list[ServerMessage],
    cancel_event: asyncio.Event,
    card_store: MagicMock,
) -> SearchOrchestrator:
    async def _collect(msg: ServerMessage) -> None:
        emitted.append(msg)

    return SearchOrchestrator(
        card_store=card_store,
        http_client=MagicMock(),
        db=db_session,
        user_id=uuid.UUID(str(user.id)),
        cancel_event=cancel_event,
        event_callback=_collect,
        settings=get_settings(),
    )


async def _saved(db: AsyncSession) -> SearchSession:
    return (await db.execute(select(SearchSession))).scalars().one()


@pytest.mark.parametrize("fails", [False, True])
async def test_search_is_saved_even_if_it_fails_partway(
    db_session: AsyncSession,
    orchestrator: SearchOrchestrator,
    emitted: list[ServerMessage],
    fails: bool,
) -> None:
    found = _card_result("a")

    async def _run(self: CardSearch, _query: str, _filters: FilterState) -> list[CardResult]:
        self.results["a"] = found
        self.rounds_completed = 2
        self.loop_usages += [_loop_usage(1), _loop_usage(2)]
        if fails:
            raise RuntimeError("provider detail that must stay private")
        return [found]

    with patch.object(CardSearch, "run", _run):
        top = await orchestrator.run("q", FilterState())

    session = await _saved(db_session)
    results = (await db_session.execute(select(SearchResult))).scalars().all()
    assert session.status == ("error" if fails else "completed")
    assert (session.loops_completed, session.total_cards_evaluated) == (2, 1)
    assert session.total_tokens == 200
    assert session.total_cost_usd is not None
    assert float(session.total_cost_usd) == pytest.approx(0.02)
    assert session.usage_stats is not None
    assert session.usage_stats["per_model"]["judge"]["call_count"] == 2
    assert session.eval_stats is not None
    assert session.eval_stats["relevant_count"] == 1
    assert [r.name for r in results] == ["Card a"]
    assert top == ([] if fails else [found])
    assert any(isinstance(m, ErrorMessage) for m in emitted) is fails
    assert not any("provider detail" in m.model_dump_json() for m in emitted)


async def test_cancelled_search_is_saved_as_cancelled(
    db_session: AsyncSession,
    orchestrator: SearchOrchestrator,
    emitted: list[ServerMessage],
    cancel_event: asyncio.Event,
) -> None:
    async def _run(_self: CardSearch, _query: str, _filters: FilterState) -> list[CardResult]:
        cancel_event.set()
        return []

    with patch.object(CardSearch, "run", _run):
        assert await orchestrator.run("q", FilterState()) == []

    session = await _saved(db_session)
    assert session.status == "cancelled"
    assert session.eval_stats is None
    assert isinstance(emitted[-1], CancelledMessage)


async def test_says_so_while_the_cards_are_loading(
    db_session: AsyncSession,
    orchestrator: SearchOrchestrator,
    emitted: list[ServerMessage],
    card_store: MagicMock,
) -> None:
    card_store.get.side_effect = CardsUnavailableError
    assert await orchestrator.run("q", FilterState()) == []
    assert (await _saved(db_session)).status == "error"
    assert isinstance(emitted[-1], ErrorMessage)
    assert "still loading" in emitted[-1].message
