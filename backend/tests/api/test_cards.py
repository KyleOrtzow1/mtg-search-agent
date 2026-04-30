"""Integration tests for GET /api/search/{session_id}/cards."""

from app.models import User
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.api.conftest import _make_completed_session, _make_search_result


async def test_cards_sort_by_power_score_desc(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user
    session = await _make_completed_session(db_session, user)

    await _make_search_result(db_session, session, name="Low", power_score=3)
    await _make_search_result(db_session, session, name="High", power_score=9)
    await _make_search_result(db_session, session, name="Mid", power_score=6)

    resp = await client.get(
        f"/api/search/{session.id}/cards?sort=power_score&order=desc",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    scores = [item["power_score"] for item in items]
    assert scores == sorted(scores, reverse=True)


async def test_cards_sort_by_cmc_asc(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user
    session = await _make_completed_session(db_session, user)

    await _make_search_result(db_session, session, name="Expensive", cmc=7.0)
    await _make_search_result(db_session, session, name="Cheap", cmc=1.0)
    await _make_search_result(db_session, session, name="Mid", cmc=3.0)

    resp = await client.get(
        f"/api/search/{session.id}/cards?sort=cmc&order=asc",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    cmcs = [item["cmc"] for item in items]
    assert cmcs == sorted(cmcs)


async def test_cards_filter_relevant_true(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user
    session = await _make_completed_session(db_session, user)

    await _make_search_result(db_session, session, name="Relevant", relevant=True)
    await _make_search_result(db_session, session, name="Irrelevant", relevant=False)

    resp = await client.get(
        f"/api/search/{session.id}/cards?relevant=true",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["items"][0]["name"] == "Relevant"
    assert all(item["relevant"] for item in data["items"])


async def test_cards_pagination(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user
    session = await _make_completed_session(db_session, user)

    for i in range(5):
        await _make_search_result(db_session, session, name=f"Card {i}", power_score=i)

    resp_page1 = await client.get(
        f"/api/search/{session.id}/cards?limit=3&offset=0",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp_page1.status_code == 200
    data1 = resp_page1.json()
    assert data1["total"] == 5
    assert len(data1["items"]) == 3
    assert data1["limit"] == 3
    assert data1["offset"] == 0

    resp_page2 = await client.get(
        f"/api/search/{session.id}/cards?limit=3&offset=3",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp_page2.status_code == 200
    data2 = resp_page2.json()
    assert len(data2["items"]) == 2

    all_names = {i["name"] for i in data1["items"]} | {i["name"] for i in data2["items"]}
    assert len(all_names) == 5


async def test_cards_returns_404_for_another_users_session(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
    db_session: AsyncSession,
) -> None:
    user, token = authenticated_user

    other = User(google_sub="other-sub-cards", email="other-cards@example.com", name="Other3")
    db_session.add(other)
    await db_session.flush()
    await db_session.refresh(other)

    other_session = await _make_completed_session(db_session, other)

    resp = await client.get(
        f"/api/search/{other_session.id}/cards",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404
