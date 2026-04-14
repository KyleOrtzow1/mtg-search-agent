from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.config import Settings, get_settings
from app.dependencies import (
    GoogleUserInfoFetcher,
    get_current_user,
    get_db,
    get_google_user_info_dep,
)
from app.models import User
from app.schemas.auth import GoogleCallbackRequest, GoogleCallbackResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/google/callback", response_model=GoogleCallbackResponse)
async def google_callback(
    payload: GoogleCallbackRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    fetch_user_info: Annotated[GoogleUserInfoFetcher, Depends(get_google_user_info_dep)],
) -> GoogleCallbackResponse:
    info = await fetch_user_info(payload.code, settings)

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

    token = create_access_token(user.id, settings)
    return GoogleCallbackResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
async def me(current_user: Annotated[User, Depends(get_current_user)]) -> UserOut:
    return UserOut.model_validate(current_user)
