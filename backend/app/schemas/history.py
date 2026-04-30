from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.card import CardFace, CardResult, ImageUris
from app.schemas.filters import FilterState


class PaginatedResponse[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class SearchSessionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    query_text: str
    filters: FilterState
    status: Literal["completed", "cancelled", "error"]
    created_at: datetime
    completed_at: datetime | None
    loops_completed: int
    total_cards_evaluated: int
    top_card_previews: list[CardResult]
    total_tokens: int | None = None
    total_cost_usd: float | None = None


class SearchResultItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    card_id: str
    name: str
    mana_cost: str
    type_line: str
    oracle_text: str
    colors: list[str]
    color_identity: list[str]
    cmc: float
    power: str | None
    toughness: str | None
    loyalty: str | None
    image_uris: ImageUris | None
    card_faces: list[CardFace] | None = None
    power_score: int
    relevant: bool
    reasoning: str
