from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import (
    InvalidTokenError,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    hash_token_id,
)
from app.config import Settings, get_settings
from app.dependencies import (
    GoogleUserInfoFetcher,
    get_current_user,
    get_db,
    get_google_user_info_dep,
)
from app.models import RefreshToken, User
from app.schemas.auth import (
    AccessTokenResponse,
    GoogleCallbackRequest,
    GoogleCallbackResponse,
    UserOut,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "refresh_token"
_REFRESH_COOKIE_PATH = "/"
_LEGACY_REFRESH_COOKIE_PATH = "/api/auth"


def _refresh_cookie_samesite(settings: Settings) -> Literal["lax", "none"]:
    # SameSite=None is required for the cookie to attach on cross-origin requests
    # such as the WebSocket handshake from the SWA frontend to the API backend on
    # different domains. None mandates Secure, so it is only used when the cookie
    # is already marked Secure (production). Local dev keeps Lax because the
    # frontend and backend share the same site (localhost).
    return "none" if settings.auth_cookie_secure else "lax"


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    samesite = _refresh_cookie_samesite(settings)
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=samesite,
        path=_REFRESH_COOKIE_PATH,
        max_age=settings.jwt_refresh_token_expire_days * 24 * 60 * 60,
    )
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=samesite,
        path=_LEGACY_REFRESH_COOKIE_PATH,
    )


@router.post("/google/callback", response_model=GoogleCallbackResponse)
async def google_callback(
    payload: GoogleCallbackRequest,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    fetch_user_info: Annotated[GoogleUserInfoFetcher, Depends(get_google_user_info_dep)],
) -> GoogleCallbackResponse:
    info = await fetch_user_info(payload.code, settings)

    whitelist = {e.strip() for e in settings.beta_whitelist_emails.lower().split(",") if e.strip()}
    if info.email.lower() not in whitelist:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This email address has not been approved for the closed beta.",
        )

    user = await db.scalar(select(User).where(User.google_sub == info.sub))
    if user is None:
        user = User(
            google_sub=info.sub,
            email=info.email,
            name=info.name,
            avatar_url=info.picture,
        )
        db.add(user)
    else:
        user.email = info.email
        user.name = info.name
        user.avatar_url = info.picture

    await db.flush()
    await db.refresh(user)

    access_token = create_access_token(user.id, settings)
    refresh_token, jti = create_refresh_token(user.id, settings)

    stored = RefreshToken(
        user_id=user.id,
        token_hash=hash_token_id(jti),
        expires_at=datetime.now(UTC) + timedelta(days=settings.jwt_refresh_token_expire_days),
    )
    db.add(stored)
    await db.flush()

    _set_refresh_cookie(response, refresh_token, settings)
    return GoogleCallbackResponse(access_token=access_token, user=UserOut.model_validate(user))


@router.post("/refresh", response_model=AccessTokenResponse)
async def refresh(
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AccessTokenResponse:
    token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No refresh token")

    try:
        claims = decode_refresh_token(token, settings)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        ) from exc

    token_hash = hash_token_id(claims.jti)
    stored = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if stored is None or stored.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        )

    user = await db.scalar(select(User).where(User.id == claims.user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    stored.revoked_at = datetime.now(UTC)

    new_access = create_access_token(user.id, settings)
    new_refresh, new_jti = create_refresh_token(user.id, settings)
    new_stored = RefreshToken(
        user_id=user.id,
        token_hash=hash_token_id(new_jti),
        expires_at=datetime.now(UTC) + timedelta(days=settings.jwt_refresh_token_expire_days),
    )
    db.add(new_stored)
    await db.flush()

    _set_refresh_cookie(response, new_refresh, settings)
    return AccessTokenResponse(access_token=new_access)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    token = request.cookies.get(REFRESH_COOKIE_NAME)
    if token:
        try:
            claims = decode_refresh_token(token, settings)
            token_hash = hash_token_id(claims.jti)
            stored = await db.scalar(
                select(RefreshToken).where(RefreshToken.token_hash == token_hash)
            )
            if stored is not None and stored.revoked_at is None:
                stored.revoked_at = datetime.now(UTC)
                await db.flush()
        except InvalidTokenError:
            pass
    samesite = _refresh_cookie_samesite(settings)
    for path in (_REFRESH_COOKIE_PATH, _LEGACY_REFRESH_COOKIE_PATH):
        response.delete_cookie(
            key=REFRESH_COOKIE_NAME,
            httponly=True,
            secure=settings.auth_cookie_secure,
            samesite=samesite,
            path=path,
        )


@router.get("/me", response_model=UserOut)
async def me(current_user: Annotated[User, Depends(get_current_user)]) -> UserOut:
    return UserOut.model_validate(current_user)
