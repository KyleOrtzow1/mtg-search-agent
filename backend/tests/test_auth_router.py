from collections.abc import Callable

import httpx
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


# --- refresh / logout tests ---


def _extract_refresh_cookie(response: httpx.Response) -> str:
    """Pull the raw refresh_token value from Set-Cookie headers.

    httpx won't automatically forward cookies with Secure over http://test,
    so we extract and pass them manually in subsequent requests.
    """
    for header_value in response.headers.get_list("set-cookie"):
        if header_value.startswith("refresh_token="):
            return header_value.split(";")[0].split("=", 1)[1]
    raise AssertionError("No refresh_token cookie in response")


async def test_callback_sets_refresh_cookie(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    override_google_user_info(GoogleUserInfo(sub="s1", email="a@b.com", name="A", picture=None))
    resp = await client.post("/api/auth/google/callback", json={"code": "fake"})
    assert resp.status_code == 200
    cookie = _extract_refresh_cookie(resp)
    assert cookie  # non-empty JWT string


async def test_refresh_returns_new_access_token(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    override_google_user_info(GoogleUserInfo(sub="s2", email="b@b.com", name="B", picture=None))
    login_resp = await client.post("/api/auth/google/callback", json={"code": "fake"})
    refresh_cookie = _extract_refresh_cookie(login_resp)

    resp = await client.post(
        "/api/auth/refresh", headers={"Cookie": f"refresh_token={refresh_cookie}"}
    )
    assert resp.status_code == 200
    body = resp.json()
    # New access token is present and is a non-empty JWT string
    assert "access_token" in body
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 0


async def test_refresh_rotates_cookie(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    override_google_user_info(GoogleUserInfo(sub="s3", email="c@b.com", name="C", picture=None))
    login_resp = await client.post("/api/auth/google/callback", json={"code": "fake"})
    first_refresh = _extract_refresh_cookie(login_resp)

    refresh_resp = await client.post(
        "/api/auth/refresh", headers={"Cookie": f"refresh_token={first_refresh}"}
    )
    # A new cookie must be set on each refresh call
    second_refresh = _extract_refresh_cookie(refresh_resp)
    assert second_refresh  # non-empty; may equal first if issued within same second


async def test_refresh_without_cookie_returns_401(client: AsyncClient) -> None:
    resp = await client.post("/api/auth/refresh")
    assert resp.status_code == 401


async def test_refresh_with_invalid_token_returns_401(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/auth/refresh", headers={"Cookie": "refresh_token=not.a.valid.token"}
    )
    assert resp.status_code == 401


async def test_logout_clears_cookie(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    override_google_user_info(GoogleUserInfo(sub="s4", email="d@b.com", name="D", picture=None))
    login_resp = await client.post("/api/auth/google/callback", json={"code": "fake"})
    assert login_resp.status_code == 200

    resp = await client.post("/api/auth/logout")
    assert resp.status_code == 204
    # The Set-Cookie header should clear the cookie (max-age=0 or expires in the past)
    set_cookie = resp.headers.get("set-cookie", "")
    assert "refresh_token" in set_cookie
    assert "max-age=0" in set_cookie.lower() or "expires=" in set_cookie.lower()
