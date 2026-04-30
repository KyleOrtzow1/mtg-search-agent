from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.card import CardResult
from app.schemas.filters import FilterState


class EvalStats(BaseModel):
    # Volume metrics
    total_returned: int
    new_cards_evaluated: int
    cache_hit_count: int

    # Relevance metrics
    relevant_count: int
    relevant_percentage: float

    # Score metrics (relevant cards only)
    avg_score_relevant: float | None
    avg_score_top_10_pct: float | None
    score_distribution: dict[str, int]

    # Card characteristic metrics (relevant cards only)
    avg_cmc_relevant: float | None
    color_distribution: dict[str, int]
    type_breakdown: dict[str, int]


class SearchSession(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    query_text: str
    filters: FilterState
    loops_completed: int
    total_cards_evaluated: int
    top_cards: list[CardResult]
    status: Literal["completed", "cancelled", "error"]
    created_at: datetime
    completed_at: datetime | None
