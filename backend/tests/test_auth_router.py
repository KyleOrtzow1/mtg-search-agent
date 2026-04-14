from collections.abc import Callable

from app.auth.google import GoogleUserInfo
from app.models import User
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def _login(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
    *,
    sub: str = "google-sub-1",
    email: str = "alice@example.com",
    name: str = "Alice",
    picture: str | None = "https://example.com/alice.png",
) -> dict:
    override_google_user_info(GoogleUserInfo(sub=sub, email=email, name=name, picture=picture))
    resp = await client.post("/api/auth/google/callback", json={"code": "fake-code"})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_callback_creates_user(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
    db_session: AsyncSession,
) -> None:
    body = await _login(client, override_google_user_info)
    assert "access_token" in body
    assert body["user"]["email"] == "alice@example.com"
    assert body["user"]["name"] == "Alice"
    assert body["user"]["avatar_url"] == "https://example.com/alice.png"

    row = await db_session.scalar(select(User).where(User.google_sub == "google-sub-1"))
    assert row is not None
    assert row.email == "alice@example.com"


async def test_callback_upserts_existing_user(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
    db_session: AsyncSession,
) -> None:
    first = await _login(client, override_google_user_info)
    second = await _login(
        client,
        override_google_user_info,
        sub="google-sub-1",
        email="alice@new.example.com",
        name="Alice Renamed",
        picture=None,
    )
    assert first["user"]["id"] == second["user"]["id"]
    assert second["user"]["email"] == "alice@new.example.com"
    assert second["user"]["name"] == "Alice Renamed"
    assert second["user"]["avatar_url"] is None

    rows = (await db_session.scalars(select(User).where(User.google_sub == "google-sub-1"))).all()
    assert len(rows) == 1


async def test_me_returns_current_user(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    body = await _login(client, override_google_user_info)
    token = body["access_token"]

    resp = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    me = resp.json()
    assert me["id"] == body["user"]["id"]
    assert me["email"] == "alice@example.com"


async def test_me_requires_token(client: AsyncClient) -> None:
    resp = await client.get("/api/auth/me")
    assert resp.status_code == 401


async def test_me_rejects_tampered_token(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    body = await _login(client, override_google_user_info)
    token = body["access_token"]
    tampered = token[:-4] + ("abcd" if token[-4:] != "abcd" else "efgh")

    resp = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {tampered}"})
    assert resp.status_code == 401


async def test_me_rejects_unknown_user(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
    db_session: AsyncSession,
) -> None:
    body = await _login(client, override_google_user_info)
    token = body["access_token"]

    # Delete the user out from under the token
    user = await db_session.scalar(select(User).where(User.google_sub == "google-sub-1"))
    assert user is not None
    await db_session.delete(user)
    await db_session.flush()

    resp = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
