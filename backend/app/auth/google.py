from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from fastapi import HTTPException, status
from jose import JWTError, jwt
from jose.exceptions import JWKError

from app.config import Settings

_TOKEN_URL = "https://oauth2.googleapis.com/token"
_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
_VALID_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}

_jwks_cache: dict | None = None


@dataclass(frozen=True)
class GoogleUserInfo:
    sub: str
    email: str
    name: str
    picture: str | None


def _reset_jwks_cache() -> None:
    global _jwks_cache
    _jwks_cache = None


async def _fetch_jwks(http_client: httpx.AsyncClient) -> dict:
    global _jwks_cache
    if _jwks_cache is None:
        resp = await http_client.get(_JWKS_URL)
        resp.raise_for_status()
        _jwks_cache = resp.json()
    assert _jwks_cache is not None
    return _jwks_cache


@asynccontextmanager
async def _maybe_client(client: httpx.AsyncClient | None):
    if client is not None:
        yield client
        return
    async with httpx.AsyncClient(timeout=10.0) as owned:
        yield owned


async def get_google_user_info(
    code: str,
    redirect_uri: str,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> GoogleUserInfo:
    async with _maybe_client(http_client) as client:
        try:
            token_resp = await client.post(
                _TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                },
            )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to reach Google token endpoint",
            ) from exc

        if token_resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Google rejected the authorization code",
            )

        token_payload = token_resp.json()
        id_token = token_payload.get("id_token")
        if not isinstance(id_token, str):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Google response missing id_token",
            )

        jwks = await _fetch_jwks(client)

    try:
        claims = jwt.decode(
            id_token,
            jwks,
            algorithms=["RS256"],
            audience=settings.google_client_id,
            options={"verify_at_hash": False},
        )
    except (JWTError, JWKError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google id_token",
        ) from exc

    issuer = claims.get("iss")
    if issuer not in _VALID_ISSUERS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token issuer",
        )

    if claims.get("email_verified") is not True:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account email is not verified",
        )

    sub = claims.get("sub")
    email = claims.get("email")
    name = claims.get("name") or email
    picture = claims.get("picture")
    if not isinstance(sub, str) or not isinstance(email, str) or not isinstance(name, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google id_token missing required claims",
        )

    return GoogleUserInfo(
        sub=sub,
        email=email,
        name=name,
        picture=picture if isinstance(picture, str) else None,
    )
