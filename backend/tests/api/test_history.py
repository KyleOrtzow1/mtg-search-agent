"""Integration tests for GET /api/search/history and GET /api/search/{id}."""

from datetime import UTC, datetime
from typing import Any

from app.models import SearchSession, User
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.api.conftest import _make_completed_session, _make_search_result

_SAMPLE_USAGE: dict[str, Any] = {
    "loops": [
        {
            "loop_number": 1,
            "stages": [
                {
                    "stage_name": "query_generation",
                    "model": "gpt-5.4",
                    "prompt_tokens": 200,
                    "completion_tokens": 80,
                    "total_tokens": 280,
                    "cached_tokens": 0,
                    "cost_usd": 0.0017,
                    "call_count": 2,
                },
                {
                    "stage_name": "evaluation",
                    "model": "gpt-5.4-nano",
                    "prompt_tokens": 300,
                    "completion_tokens": 120,
                    "total_tokens": 420,
                    "cached_tokens": 0,
                    "cost_usd": 0.00021,
                    "call_count": 1,
                },
                {
                    "stage_name": "decision",
                    "model": "gpt-5.4",
                    "prompt_tokens": 150,
                    "completion_tokens": 60,
                    "total_tokens": 210,
                    "cached_tokens": 0,
                    "cost_usd": 0.00128,
                    "call_count": 1,
                },
            ],
            "total_prompt_tokens": 650,
            "total_completion_tokens": 260,
            "total_tokens": 910,
            "total_cost_usd": 0.00319,
        }
    ],
    "total_prompt_tokens": 650,
    "total_completion_tokens": 260,
    "total_tokens": 910,
    "total_cost_usd": 0.00319,
    "per_model": {
        "gpt-5.4": {
            "prompt_tokens": 350,
            "completion_tokens": 140,
            "total_tokens": 490,
            "cached_tokens": 0,
            "cost_usd": 0.00298,
            "call_count": 3,
        },
        "gpt-5.4-nano": {
            "prompt_tokens": 300,
            "completion_tokens": 120,
            "total_tokens": 420,
            "cached_tokens": 0,
            "cost_usd": 0.00021,
            "call_count": 1,
        },
    },
}


async def test_history_returns_only_current_user_completed_sessions(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user

    other = User(google_sub="other-sub-hist", email="other-hist@example.com", name="Other")
    db_session.add(other)
    await db_session.flush()
    await db_session.refresh(other)

    await _make_completed_session(db_session, user, query_text="my query")
    await _make_completed_session(db_session, other, query_text="other query")

    resp = await client.get("/api/search/history", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["items"][0]["query_text"] == "my query"


async def test_history_excludes_non_completed_sessions(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user

    await _make_completed_session(db_session, user, query_text="completed query")

    in_progress = SearchSession(
        user_id=user.id,
        query_text="in progress query",
        filters={
            "colors": [],
            "format": None,
            "max_cmc": None,
            "card_types": [],
            "color_filter_mode": "identity",
        },
        loops_completed=0,
        total_cards_evaluated=0,
        top_cards=None,
        status="in_progress",
        completed_at=None,
    )
    db_session.add(in_progress)
    await db_session.flush()

    resp = await client.get("/api/search/history", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert all(item["status"] == "completed" for item in data["items"])


async def test_get_session_returns_404_for_another_users_session(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user

    other = User(google_sub="other-sub-detail", email="other-detail@example.com", name="Other2")
    db_session.add(other)
    await db_session.flush()
    await db_session.refresh(other)

    other_session = await _make_completed_session(db_session, other, query_text="private")

    resp = await client.get(
        f"/api/search/{other_session.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


async def test_get_session_returns_summary(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user
    session = await _make_completed_session(db_session, user, query_text="my session")

    resp = await client.get(
        f"/api/search/{session.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["query_text"] == "my session"
    assert data["status"] == "completed"
    assert "top_card_previews" in data


async def test_get_session_usage_returns_search_usage(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user
    session = SearchSession(
        user_id=user.id,
        query_text="usage test",
        filters={
            "colors": [],
            "format": None,
            "max_cmc": None,
            "card_types": [],
            "color_filter_mode": "identity",
        },
        loops_completed=1,
        total_cards_evaluated=5,
        top_cards=[],
        status="completed",
        completed_at=datetime.now(UTC),
        usage_stats=_SAMPLE_USAGE,
        total_tokens=910,
        total_cost_usd=0.00319,
    )
    db_session.add(session)
    await db_session.flush()
    await db_session.refresh(session)

    resp = await client.get(
        f"/api/search/{session.id}/usage",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_tokens"] == 910
    assert len(data["loops"]) == 1
    assert len(data["loops"][0]["stages"]) == 3
    assert "gpt-5.4" in data["per_model"]


async def test_get_session_usage_returns_404_for_another_users_session(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user

    other = User(google_sub="other-sub-usage", email="other-usage@example.com", name="Other3")
    db_session.add(other)
    await db_session.flush()
    await db_session.refresh(other)

    other_session = await _make_completed_session(db_session, other, query_text="private")

    resp = await client.get(
        f"/api/search/{other_session.id}/usage",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


async def test_get_session_usage_returns_404_when_stats_not_available(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user
    session = await _make_completed_session(db_session, user, query_text="no usage")
    # usage_stats is NULL by default in _make_completed_session

    resp = await client.get(
        f"/api/search/{session.id}/usage",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# /stats endpoint
# ---------------------------------------------------------------------------


_PERSISTED_STATS: dict[str, Any] = {
    "total_returned": 4,
    "new_cards_evaluated": 4,
    "cache_hit_count": 0,
    "relevant_count": 3,
    "relevant_percentage": 0.75,
    "avg_score_relevant": 8.0,
    "avg_score_top_10_pct": 9.0,
    "score_distribution": {"1-3": 0, "4-6": 0, "7-10": 3},
    "avg_cmc_relevant": 3.0,
    "color_distribution": {"W": 0, "U": 0, "B": 0, "R": 0, "G": 3, "C": 0},
    "type_breakdown": {"Creature": 3},
}


async def test_get_session_stats_fast_path_returns_persisted_stats(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user
    session = await _make_completed_session(db_session, user, query_text="with stats")
    session.eval_stats = _PERSISTED_STATS
    await db_session.flush()

    resp = await client.get(
        f"/api/search/{session.id}/stats",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_returned"] == 4
    assert data["relevant_count"] == 3
    assert data["score_distribution"]["7-10"] == 3


async def test_get_session_stats_lazy_backfill_computes_and_persists(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    """Legacy session with eval_stats=NULL: first /stats call computes from
    SearchResult rows and persists the result."""
    user, token = authenticated_user
    session = await _make_completed_session(db_session, user, query_text="legacy")
    assert session.eval_stats is None

    # Three relevant green creatures + one irrelevant.
    await _make_search_result(db_session, session, name="A", power_score=9, relevant=True, cmc=2.0)
    await _make_search_result(db_session, session, name="B", power_score=8, relevant=True, cmc=4.0)
    await _make_search_result(db_session, session, name="C", power_score=7, relevant=True, cmc=3.0)
    await _make_search_result(db_session, session, name="D", power_score=2, relevant=False, cmc=1.0)

    resp = await client.get(
        f"/api/search/{session.id}/stats",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_returned"] == 4
    assert data["new_cards_evaluated"] == 4
    assert data["cache_hit_count"] == 0
    assert data["relevant_count"] == 3
    assert data["score_distribution"]["7-10"] == 3
    assert data["color_distribution"]["G"] == 3
    assert data["type_breakdown"]["Creature"] == 3

    # eval_stats should be persisted now
    await db_session.refresh(session)
    assert session.eval_stats is not None
    assert session.eval_stats["relevant_count"] == 3


async def test_get_session_stats_returns_404_for_another_users_session(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user

    other = User(google_sub="other-sub-stats", email="other-stats@example.com", name="OtherStats")
    db_session.add(other)
    await db_session.flush()
    await db_session.refresh(other)

    other_session = await _make_completed_session(db_session, other, query_text="private")

    resp = await client.get(
        f"/api/search/{other_session.id}/stats",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


async def test_get_session_stats_empty_session_returns_zeroed_stats(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    """Completed session with no SearchResult rows returns zero-valued stats
    rather than 404 — UI can still render the empty state."""
    user, token = authenticated_user
    session = await _make_completed_session(db_session, user, query_text="empty")

    resp = await client.get(
        f"/api/search/{session.id}/stats",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_returned"] == 0
    assert data["relevant_count"] == 0
    assert data["avg_score_relevant"] is None
