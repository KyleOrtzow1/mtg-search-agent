from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.models import SearchResult, User
from app.models.search_session import SearchSession as SearchSessionModel
from app.schemas.card import CardResult
from app.schemas.filters import FilterState
from app.schemas.history import PaginatedResponse, SearchResultItem, SearchSessionSummary
from app.schemas.search import EvalStats
from app.schemas.usage import SearchUsage
from app.search.stats import compute_stats_from_card_results

router = APIRouter(prefix="/api/search", tags=["history"])


def _session_to_summary(session: SearchSessionModel) -> SearchSessionSummary:
    raw_top_cards: list[dict] = session.top_cards or []
    previews = [CardResult.model_validate(c) for c in raw_top_cards[:5]]
    return SearchSessionSummary.model_validate(
        {
            "id": session.id,
            "query_text": session.query_text,
            "filters": FilterState.model_validate(session.filters),
            "status": session.status,
            "created_at": session.created_at,
            "completed_at": session.completed_at,
            "loops_completed": session.loops_completed,
            "total_cards_evaluated": session.total_cards_evaluated,
            "top_card_previews": previews,
            "total_tokens": session.total_tokens,
            "total_cost_usd": float(session.total_cost_usd)
            if session.total_cost_usd is not None
            else None,
        }
    )


@router.get("/history", response_model=PaginatedResponse[SearchSessionSummary])
async def list_history(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[SearchSessionSummary]:
    count_q = (
        select(func.count())
        .select_from(SearchSessionModel)
        .where(
            SearchSessionModel.user_id == current_user.id,
            SearchSessionModel.status == "completed",
        )
    )
    total = await db.scalar(count_q) or 0

    rows_q = (
        select(SearchSessionModel)
        .where(
            SearchSessionModel.user_id == current_user.id,
            SearchSessionModel.status == "completed",
        )
        .order_by(SearchSessionModel.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.scalars(rows_q)).all()

    return PaginatedResponse(
        items=[_session_to_summary(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{session_id}", response_model=SearchSessionSummary)
async def get_session(
    session_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SearchSessionSummary:
    session = await db.scalar(select(SearchSessionModel).where(SearchSessionModel.id == session_id))
    if session is None or session.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return _session_to_summary(session)


@router.get("/{session_id}/cards", response_model=PaginatedResponse[SearchResultItem])
async def list_session_cards(
    session_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    sort: Annotated[Literal["power_score", "cmc", "relevant"], Query()] = "power_score",
    order: Annotated[Literal["asc", "desc"], Query()] = "desc",
    relevant: Annotated[bool | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[SearchResultItem]:
    session = await db.scalar(select(SearchSessionModel).where(SearchSessionModel.id == session_id))
    if session is None or session.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    sort_col = {
        "power_score": SearchResult.power_score,
        "cmc": SearchResult.cmc,
        "relevant": SearchResult.relevant,
    }[sort]
    order_col = sort_col.asc() if order == "asc" else sort_col.desc()

    base_filter = [SearchResult.session_id == session_id]
    if relevant is not None:
        base_filter.append(SearchResult.relevant == relevant)

    count_q = select(func.count()).select_from(SearchResult).where(*base_filter)
    total = await db.scalar(count_q) or 0

    rows_q = (
        select(SearchResult)
        .where(*base_filter)
        .order_by(order_col, SearchResult.id)
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.scalars(rows_q)).all()

    return PaginatedResponse(
        items=[SearchResultItem.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def _search_result_to_card_result(row: SearchResult) -> CardResult:
    return CardResult.model_validate(
        {
            "id": row.card_id,
            "name": row.name,
            "mana_cost": row.mana_cost,
            "type_line": row.type_line,
            "oracle_text": row.oracle_text,
            "colors": row.colors,
            "color_identity": row.color_identity,
            "cmc": row.cmc,
            "power": row.power,
            "toughness": row.toughness,
            "loyalty": row.loyalty,
            "image_uris": row.image_uris,
            "card_faces": row.card_faces or [],
            "power_score": row.power_score,
            "relevant": row.relevant,
            "reasoning": row.reasoning,
        }
    )


@router.get("/{session_id}/stats", response_model=EvalStats)
async def get_session_stats(
    session_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EvalStats:
    """Return aggregated EvalStats for a completed session.

    Fast path: returns the stats column written at search completion.
    Lazy backfill: for sessions that predate the eval_stats column, loads
    persisted SearchResult rows, computes stats, persists them on the session,
    and returns. The slow path runs at most once per legacy session.
    """
    session = await db.scalar(select(SearchSessionModel).where(SearchSessionModel.id == session_id))
    if session is None or session.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    if session.eval_stats is not None:
        return EvalStats.model_validate(session.eval_stats)

    rows = (
        await db.scalars(select(SearchResult).where(SearchResult.session_id == session_id))
    ).all()
    card_results = [_search_result_to_card_result(r) for r in rows]
    stats = compute_stats_from_card_results(card_results)

    session.eval_stats = stats.model_dump()
    await db.commit()

    return stats


@router.get("/{session_id}/usage", response_model=SearchUsage)
async def get_session_usage(
    session_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SearchUsage:
    session = await db.scalar(select(SearchSessionModel).where(SearchSessionModel.id == session_id))
    if session is None or session.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session.usage_stats is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Usage stats not available"
        )
    return SearchUsage.model_validate(session.usage_stats)
