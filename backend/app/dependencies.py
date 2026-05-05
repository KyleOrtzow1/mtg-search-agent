from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import HTTPConnection

from app.auth.google import GoogleUserInfo, get_google_user_info
from app.auth.jwt import InvalidTokenError, decode_access_token
from app.config import Settings, get_settings
from app.db import get_session_factory
from app.models import User

_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/google/callback", auto_error=True)

GoogleUserInfoFetcher = Callable[[str, Settings], Awaitable[GoogleUserInfo]]


def get_openai_client(connection: HTTPConnection) -> AsyncOpenAI:
    """
    Return the lifespan-managed OpenAI async client.
    Override in tests via app.dependency_overrides[get_openai_client].
    """
    return connection.app.state.openai


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Database session dependency. Commits on success, rolls back on exception.
    Override in tests via app.dependency_overrides[get_db].
    """
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_google_user_info_dep() -> GoogleUserInfoFetcher:
    """
    Return the Google user-info fetcher. Tests override this to bypass real OAuth.
    """
    return get_google_user_info


async def get_current_user(
    token: Annotated[str, Depends(_oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    try:
        user_id = decode_access_token(token, settings)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = await db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
