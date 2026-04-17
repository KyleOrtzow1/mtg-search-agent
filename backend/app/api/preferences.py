from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.models import User
from app.models.user_preferences import UserPreferences
from app.schemas.filters import FilterState

router = APIRouter(prefix="/api/preferences", tags=["preferences"])


def _prefs_to_filter_state(prefs: UserPreferences) -> FilterState:
    return FilterState.model_validate(
        {
            "colors": prefs.colors,
            "format": prefs.format,
            "max_cmc": prefs.max_cmc,
            "card_types": prefs.card_types,
            "color_filter_mode": prefs.color_filter_mode,
        }
    )


@router.get("", response_model=FilterState)
async def get_preferences(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FilterState:
    prefs = await db.scalar(
        select(UserPreferences).where(UserPreferences.user_id == current_user.id)
    )
    if prefs is None:
        return FilterState()
    return _prefs_to_filter_state(prefs)


@router.put("", response_model=FilterState)
async def put_preferences(
    body: FilterState,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FilterState:
    prefs = await db.scalar(
        select(UserPreferences).where(UserPreferences.user_id == current_user.id)
    )
    if prefs is None:
        prefs = UserPreferences(
            user_id=current_user.id,
            colors=list(body.colors),
            format=body.format,
            max_cmc=body.max_cmc,
            card_types=list(body.card_types),
            color_filter_mode=body.color_filter_mode,
        )
        db.add(prefs)
    else:
        prefs.colors = list(body.colors)
        prefs.format = body.format
        prefs.max_cmc = body.max_cmc
        prefs.card_types = list(body.card_types)
        prefs.color_filter_mode = body.color_filter_mode
    await db.commit()
    return _prefs_to_filter_state(prefs)
