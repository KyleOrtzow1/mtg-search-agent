"""Integration tests for GET /api/search/history and GET /api/search/{id}."""

from app.models import SearchSession, User
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.api.conftest import _make_completed_session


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
