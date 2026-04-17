import uuid
from datetime import UTC, datetime
from typing import Any

from app.models import SearchResult, SearchSession, User
from sqlalchemy.ext.asyncio import AsyncSession


async def _make_completed_session(
    db: AsyncSession,
    user: User,
    query_text: str = "test query",
    top_cards: list[dict[str, Any]] | None = None,
) -> SearchSession:
    session = SearchSession(
        user_id=user.id,
        query_text=query_text,
        filters={
            "colors": [],
            "format": None,
            "max_cmc": None,
            "card_types": [],
            "color_filter_mode": "identity",
        },
        loops_completed=2,
        total_cards_evaluated=20,
        top_cards=top_cards or [],
        status="completed",
        completed_at=datetime.now(UTC),
    )
    db.add(session)
    await db.flush()
    await db.refresh(session)
    return session


async def _make_search_result(
    db: AsyncSession,
    session: SearchSession,
    *,
    card_id: str | None = None,
    name: str = "Test Card",
    power_score: int = 8,
    relevant: bool = True,
    cmc: float = 3.0,
) -> SearchResult:
    result = SearchResult(
        session_id=session.id,
        card_id=card_id or str(uuid.uuid4()),
        name=name,
        mana_cost="{2}{G}",
        type_line="Creature — Beast",
        oracle_text="",
        colors=["G"],
        color_identity=["G"],
        cmc=cmc,
        power="3",
        toughness="3",
        loyalty=None,
        image_uris=None,
        power_score=power_score,
        relevant=relevant,
        reasoning="Strong card",
    )
    db.add(result)
    await db.flush()
    await db.refresh(result)
    return result
