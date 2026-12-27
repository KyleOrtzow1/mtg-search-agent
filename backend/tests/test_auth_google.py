import base64
import time
from collections.abc import Callable
from urllib.parse import parse_qs

import httpx
import pytest
from app.auth.google import _reset_jwks_cache, get_google_user_info
from app.config import Settings
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from jose import jwt

CLIENT_ID = "test-client-id.apps.googleusercontent.com"
ISSUER = "https://accounts.google.com"
KID = "test-kid"
REDIRECT_URI = "https://cards.example.com/signed-in"


def _b64u_int(n: int) -> str:
    length = (n.bit_length() + 7) // 8
    return base64.urlsafe_b64encode(n.to_bytes(length, "big")).rstrip(b"=").decode()


def _keypair() -> tuple[bytes, dict]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    numbers = priv.public_key().public_numbers()
    jwks = {
        "keys": [
            {
                "kty": "RSA",
                "use": "sig",
                "alg": "RS256",
                "kid": KID,
                "n": _b64u_int(numbers.n),
                "e": _b64u_int(numbers.e),
            }
        ]
    }
    return pem, jwks


def _make_id_token(
    pem: bytes,
    *,
    aud: str = CLIENT_ID,
    iss: str = ISSUER,
    sub: str = "google-sub-12345",
    email: str = "alice@example.com",
    name: str = "Alice",
    picture: str | None = "https://example.com/alice.jpg",
    email_verified: bool | None = True,
) -> str:
    now = int(time.time())
    claims: dict = {
        "iss": iss,
        "aud": aud,
        "sub": sub,
        "email": email,
        "name": name,
        "iat": now,
        "exp": now + 3600,
    }
    if picture is not None:
        claims["picture"] = picture
    if email_verified is not None:
        claims["email_verified"] = email_verified
    return jwt.encode(claims, pem, algorithm="RS256", headers={"kid": KID})


def _settings() -> Settings:
    return Settings(
        google_client_id=CLIENT_ID,
        google_client_secret="test-secret",
        jwt_secret="test-jwt-secret-thirty-two-bytes!!",
    )


def _make_client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def _clear_jwks_cache() -> None:
    _reset_jwks_cache()


async def test_happy_path_returns_user_info() -> None:
    pem, jwks = _keypair()
    id_token = _make_id_token(pem)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            assert parse_qs(request.content.decode())["redirect_uri"] == [REDIRECT_URI]
            return httpx.Response(200, json={"id_token": id_token})
        if request.url.host == "www.googleapis.com":
            return httpx.Response(200, json=jwks)
        return httpx.Response(404)

    async with _make_client(handler) as client:
        info = await get_google_user_info(
            "fake-code", REDIRECT_URI, _settings(), http_client=client
        )

    assert info.sub == "google-sub-12345"
    assert info.email == "alice@example.com"
    assert info.name == "Alice"
    assert info.picture == "https://example.com/alice.jpg"


async def test_bad_id_token_rejected() -> None:
    _, jwks = _keypair()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"id_token": "not.a.valid.jwt"})
        return httpx.Response(200, json=jwks)

    async with _make_client(handler) as client:
        with pytest.raises(HTTPException) as exc:
            await get_google_user_info("fake-code", REDIRECT_URI, _settings(), http_client=client)
    assert exc.value.status_code == 401


async def test_audience_mismatch_rejected() -> None:
    pem, jwks = _keypair()
    id_token = _make_id_token(pem, aud="some-other-client-id")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"id_token": id_token})
        return httpx.Response(200, json=jwks)

    async with _make_client(handler) as client:
        with pytest.raises(HTTPException) as exc:
            await get_google_user_info("fake-code", REDIRECT_URI, _settings(), http_client=client)
    assert exc.value.status_code == 401


async def test_bad_issuer_rejected() -> None:
    pem, jwks = _keypair()
    id_token = _make_id_token(pem, iss="https://evil.example.com")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"id_token": id_token})
        return httpx.Response(200, json=jwks)

    async with _make_client(handler) as client:
        with pytest.raises(HTTPException) as exc:
            await get_google_user_info("fake-code", REDIRECT_URI, _settings(), http_client=client)
    assert exc.value.status_code == 401


async def test_google_rejects_code() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(404)

    async with _make_client(handler) as client:
        with pytest.raises(HTTPException) as exc:
            await get_google_user_info("bad-code", REDIRECT_URI, _settings(), http_client=client)
    assert exc.value.status_code == 401


async def test_missing_id_token_rejected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "opaque"})
        return httpx.Response(404)

    async with _make_client(handler) as client:
        with pytest.raises(HTTPException) as exc:
            await get_google_user_info("fake-code", REDIRECT_URI, _settings(), http_client=client)
    assert exc.value.status_code == 401


async def test_unverified_email_rejected() -> None:
    pem, jwks = _keypair()
    id_token = _make_id_token(pem, email_verified=False)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"id_token": id_token})
        return httpx.Response(200, json=jwks)

    async with _make_client(handler) as client:
        with pytest.raises(HTTPException) as exc:
            await get_google_user_info("fake-code", REDIRECT_URI, _settings(), http_client=client)
    assert exc.value.status_code == 401


async def test_missing_email_verified_claim_rejected() -> None:
    pem, jwks = _keypair()
    id_token = _make_id_token(pem, email_verified=None)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"id_token": id_token})
        return httpx.Response(200, json=jwks)

    async with _make_client(handler) as client:
        with pytest.raises(HTTPException) as exc:
            await get_google_user_info("fake-code", REDIRECT_URI, _settings(), http_client=client)
    assert exc.value.status_code == 401
