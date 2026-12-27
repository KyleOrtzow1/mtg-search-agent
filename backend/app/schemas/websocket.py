from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.card import Card, CardResult
from app.schemas.filters import FilterState
from app.schemas.search import EvalStats

# ---------------------------------------------------------------------------
# Server -> Client messages
# ---------------------------------------------------------------------------


class SearchStartedMessage(BaseModel):
    type: Literal["search_started"] = "search_started"
    max_loops: int


class LoopStartedMessage(BaseModel):
    type: Literal["loop_started"] = "loop_started"
    iteration: int


class QueryGeneratedMessage(BaseModel):
    type: Literal["query_generated"] = "query_generated"
    query: str  # In words, what this round looks for
    explanation: str


class CardsFoundMessage(BaseModel):
    type: Literal["cards_found"] = "cards_found"
    total_returned: int
    new_cards: int
    cached: int
    cards: list[Card]  # new cards only, cache hits excluded


class EvaluationProgressMessage(BaseModel):
    type: Literal["evaluation_progress"] = "evaluation_progress"
    cards_evaluated: int
    total_cards: int


class EvaluationBatchMessage(BaseModel):
    type: Literal["evaluation_batch"] = "evaluation_batch"
    results: list[CardResult]


class EvaluationCompleteMessage(BaseModel):
    type: Literal["evaluation_complete"] = "evaluation_complete"
    stats: EvalStats


class DecisionMessage(BaseModel):
    type: Literal["decision"] = "decision"
    should_continue: bool
    reasoning: str


class SearchCompleteMessage(BaseModel):
    type: Literal["search_complete"] = "search_complete"
    top_cards: list[CardResult]
    total_loops: int


class ErrorMessage(BaseModel):
    type: Literal["error"] = "error"
    message: str
    recoverable: bool


class CancelledMessage(BaseModel):
    type: Literal["cancelled"] = "cancelled"


class SearchInProgressMessage(BaseModel):
    type: Literal["search_in_progress"] = "search_in_progress"
    query: str


ServerMessage = Annotated[
    SearchStartedMessage
    | LoopStartedMessage
    | QueryGeneratedMessage
    | CardsFoundMessage
    | EvaluationProgressMessage
    | EvaluationBatchMessage
    | EvaluationCompleteMessage
    | DecisionMessage
    | SearchCompleteMessage
    | ErrorMessage
    | CancelledMessage
    | SearchInProgressMessage,
    Field(discriminator="type"),
]


# ---------------------------------------------------------------------------
# Client -> Server messages
# ---------------------------------------------------------------------------


class StartSearchMessage(BaseModel):
    type: Literal["start_search"] = "start_search"
    query: str = Field(min_length=1)
    filters: FilterState

    @field_validator("query", mode="before")
    @classmethod
    def _strip_query(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class CancelMessage(BaseModel):
    type: Literal["cancel"] = "cancel"


ClientMessage = Annotated[
    StartSearchMessage | CancelMessage,
    Field(discriminator="type"),
]
