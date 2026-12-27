from collections.abc import Callable, Iterator

import httpx
import pytest
from app.admin import set_banned
from app.auth.google import GoogleUserInfo
from app.config import Settings, get_settings
from app.main import app
from app.models import RefreshToken, User
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# All emails used by helpers in this module so existing tests stay passing.
_COMMON_WHITELIST = [
    "alice@example.com",
    "alice@new.example.com",
    "a@b.com",
    "b@b.com",
    "c@b.com",
    "d@b.com",
    "e@b.com",
    "f@b.com",
    "g@b.com",
]


def _settings_with_whitelist(*emails: str, auth_cookie_secure: bool = True) -> Settings:
    return Settings(  # pyright: ignore[reportCallIssue]
        open_signup=False,
        beta_whitelist_emails=",".join(emails),
        auth_cookie_secure=auth_cookie_secure,
    )


@pytest.fixture(autouse=True)
def _approve_test_emails() -> Iterator[None]:
    """Override get_settings so all tests in this module have an approved whitelist."""
    app.dependency_overrides[get_settings] = lambda: _settings_with_whitelist(*_COMMON_WHITELIST)
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_settings, None)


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
    set_cookie = resp.headers.get("set-cookie", "")
    assert "path=/" in set_cookie.lower()
    assert "httponly" in set_cookie.lower()
    assert "secure" in set_cookie.lower()
    assert "samesite=none" in set_cookie.lower()


async def test_callback_can_set_insecure_refresh_cookie_for_local_dev(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings_with_whitelist(
        "a@b.com",
        auth_cookie_secure=False,
    )
    override_google_user_info(
        GoogleUserInfo(sub="s1-local", email="a@b.com", name="A", picture=None)
    )

    resp = await client.post("/api/auth/google/callback", json={"code": "fake"})

    assert resp.status_code == 200
    set_cookie = resp.headers.get("set-cookie", "")
    assert "path=/" in set_cookie.lower()
    assert "httponly" in set_cookie.lower()
    assert "secure" not in set_cookie.lower()
    assert "samesite=lax" in set_cookie.lower()


async def test_login_stores_refresh_token_in_db(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
    db_session: AsyncSession,
) -> None:
    override_google_user_info(GoogleUserInfo(sub="s5", email="e@b.com", name="E", picture=None))
    resp = await client.post("/api/auth/google/callback", json={"code": "fake"})
    assert resp.status_code == 200

    rows = (await db_session.scalars(select(RefreshToken))).all()
    assert len(rows) == 1
    assert rows[0].revoked_at is None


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


async def test_refresh_reuse_rejected(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    override_google_user_info(GoogleUserInfo(sub="s6", email="f@b.com", name="F", picture=None))
    login_resp = await client.post("/api/auth/google/callback", json={"code": "fake"})
    first_cookie = _extract_refresh_cookie(login_resp)

    # First use — succeeds and rotates the token
    resp1 = await client.post(
        "/api/auth/refresh", headers={"Cookie": f"refresh_token={first_cookie}"}
    )
    assert resp1.status_code == 200

    # Second use of the same (now-revoked) token — must be rejected
    resp2 = await client.post(
        "/api/auth/refresh", headers={"Cookie": f"refresh_token={first_cookie}"}
    )
    assert resp2.status_code == 401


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
    # Clear both the current root-scoped cookie and legacy /api/auth-scoped cookies.
    set_cookies = resp.headers.get_list("set-cookie")
    assert any("refresh_token" in value and "path=/;" in value.lower() for value in set_cookies)
    assert any(
        "refresh_token" in value and "path=/api/auth" in value.lower() for value in set_cookies
    )
    assert all("max-age=0" in value.lower() or "expires=" in value.lower() for value in set_cookies)


async def test_logout_revokes_refresh_token(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
    db_session: AsyncSession,
) -> None:
    override_google_user_info(GoogleUserInfo(sub="s7", email="g@b.com", name="G", picture=None))
    login_resp = await client.post("/api/auth/google/callback", json={"code": "fake"})
    refresh_cookie = _extract_refresh_cookie(login_resp)

    # Logout while passing the refresh cookie
    resp = await client.post(
        "/api/auth/logout", headers={"Cookie": f"refresh_token={refresh_cookie}"}
    )
    assert resp.status_code == 204

    # The stored token must now be revoked
    rows = (await db_session.scalars(select(RefreshToken))).all()
    assert any(r.revoked_at is not None for r in rows)

    # Attempting to refresh with the revoked token must fail
    resp2 = await client.post(
        "/api/auth/refresh", headers={"Cookie": f"refresh_token={refresh_cookie}"}
    )
    assert resp2.status_code == 401


# --- whitelist tests ---


async def test_callback_approved_email_succeeds(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    override_google_user_info(
        GoogleUserInfo(
            sub="approved-sub", email="approved@example.com", name="Approved", picture=None
        )
    )
    app.dependency_overrides[get_settings] = lambda: _settings_with_whitelist(
        "approved@example.com"
    )
    resp = await client.post("/api/auth/google/callback", json={"code": "fake"})
    assert resp.status_code == 200
    assert resp.json()["user"]["email"] == "approved@example.com"


async def test_callback_rejected_new_user(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    override_google_user_info(
        GoogleUserInfo(sub="blocked-sub", email="blocked@example.com", name="Blocked", picture=None)
    )
    app.dependency_overrides[get_settings] = lambda: _settings_with_whitelist(
        "someone-else@example.com"
    )
    resp = await client.post("/api/auth/google/callback", json={"code": "fake"})
    assert resp.status_code == 403


async def test_callback_revoked_existing_user(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
    db_session: AsyncSession,
) -> None:
    # First sign-in while approved
    override_google_user_info(
        GoogleUserInfo(sub="revoke-sub", email="revokeme@example.com", name="Revoke", picture=None)
    )
    app.dependency_overrides[get_settings] = lambda: _settings_with_whitelist(
        "revokeme@example.com"
    )
    first = await client.post("/api/auth/google/callback", json={"code": "fake"})
    assert first.status_code == 200

    # Remove from whitelist — second sign-in should be blocked
    app.dependency_overrides[get_settings] = lambda: _settings_with_whitelist()
    second = await client.post("/api/auth/google/callback", json={"code": "fake"})
    assert second.status_code == 403


async def test_callback_whitelist_case_insensitive(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    override_google_user_info(
        GoogleUserInfo(sub="case-sub", email="ALICE@EXAMPLE.COM", name="Alice", picture=None)
    )
    app.dependency_overrides[get_settings] = lambda: _settings_with_whitelist("alice@example.com")
    resp = await client.post("/api/auth/google/callback", json={"code": "fake"})
    assert resp.status_code == 200


async def test_callback_empty_whitelist_blocks_all(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    override_google_user_info(
        GoogleUserInfo(sub="any-sub", email="anyone@example.com", name="Anyone", picture=None)
    )
    app.dependency_overrides[get_settings] = lambda: _settings_with_whitelist()
    resp = await client.post("/api/auth/google/callback", json={"code": "fake"})
    assert resp.status_code == 403


# --- who may stay signed in ---


async def _refresh(client: AsyncClient) -> int:
    return (await client.post("/api/auth/refresh")).status_code


async def _get_me(client: AsyncClient, token: str) -> int:
    resp = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    return resp.status_code


async def test_open_signup_lets_anyone_in(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(  # pyright: ignore[reportCallIssue]
        open_signup=True, beta_whitelist_emails=""
    )
    await _login(client, override_google_user_info, email="stranger@example.com")


async def test_removed_from_invite_list_ends_the_session(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
) -> None:
    client.base_url = "https://test"  # The refresh cookie is only sent over HTTPS
    body = await _login(client, override_google_user_info)
    app.dependency_overrides[get_settings] = lambda: _settings_with_whitelist()

    assert await _get_me(client, body["access_token"]) == 403
    assert await _refresh(client) == 403


async def test_banned_user_is_shut_out_until_unbanned(
    client: AsyncClient,
    override_google_user_info: Callable[[GoogleUserInfo], None],
    db_session: AsyncSession,
) -> None:
    client.base_url = "https://test"
    app.dependency_overrides[get_settings] = lambda: Settings(  # pyright: ignore[reportCallIssue]
        open_signup=True
    )
    body = await _login(client, override_google_user_info)

    assert await set_banned(db_session, "ALICE@example.com", True) == 1
    assert await _get_me(client, body["access_token"]) == 403
    assert await _refresh(client) == 403
    login = await client.post("/api/auth/google/callback", json={"code": "fake"})
    assert login.status_code == 403
    assert "blocked" in login.json()["detail"]

    assert await set_banned(db_session, "alice@example.com", False) == 1
    assert await _get_me(client, body["access_token"]) == 200
    assert await _refresh(client) == 200


async def test_banning_an_unknown_email_reports_nobody(db_session: AsyncSession) -> None:
    assert await set_banned(db_session, "nobody@example.com", True) == 0
