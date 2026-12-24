import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.cards.store import CardStore, CardsUnavailableError
from app.config import Settings
from app.models.search_result import SearchResult
from app.models.search_session import SearchSession as SearchSessionModel
from app.schemas.card import CardResult
from app.schemas.filters import FilterState
from app.schemas.usage import LoopUsage, ModelUsageSummary, SearchUsage
from app.schemas.websocket import CancelledMessage, ErrorMessage, ServerMessage
from app.search.card_search import CardSearch
from app.search.decision_client import DecisionClient
from app.search.stats import compute_stats
from app.search.writer import SearchWriter, list_tags

logger = logging.getLogger(__name__)

_GENERIC_SEARCH_ERROR_MESSAGE = "Search failed due to an internal error. Please try again."
_CARDS_LOADING_MESSAGE = "The card list is still loading. Try again in a few minutes."


def _build_search_usage(loop_usages: list[LoopUsage]) -> SearchUsage:
    prompt = sum(lu.total_prompt_tokens for lu in loop_usages)
    completion = sum(lu.total_completion_tokens for lu in loop_usages)

    per_model: dict[str, ModelUsageSummary] = {}
    for loop in loop_usages:
        for stage in loop.stages:
            m = per_model.setdefault(
                stage.model,
                ModelUsageSummary(
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    cached_tokens=0,
                    cost_usd=0.0,
                    call_count=0,
                ),
            )
            per_model[stage.model] = ModelUsageSummary(
                prompt_tokens=m.prompt_tokens + stage.prompt_tokens,
                completion_tokens=m.completion_tokens + stage.completion_tokens,
                total_tokens=m.total_tokens + stage.total_tokens,
                cached_tokens=m.cached_tokens + stage.cached_tokens,
                cost_usd=m.cost_usd + stage.cost_usd,
                call_count=m.call_count + stage.call_count,
            )

    return SearchUsage(
        loops=loop_usages,
        total_prompt_tokens=prompt,
        total_completion_tokens=completion,
        total_tokens=prompt + completion,
        total_cost_usd=sum(lu.total_cost_usd for lu in loop_usages),
        per_model=per_model,
    )


class SearchOrchestrator:
    """Runs one search and saves it to the user's history.

    Injected dependencies keep this class testable without FastAPI or WebSocket.
    The event_callback decouples progress emission from transport: the WS handler
    provides a callback that serializes and sends ServerMessage objects.
    """

    def __init__(
        self,
        card_store: CardStore,
        http_client: httpx.AsyncClient,
        db: AsyncSession,
        user_id: UUID,
        cancel_event: asyncio.Event,
        event_callback: Callable[[ServerMessage], Awaitable[None]],
        settings: Settings,
    ) -> None:
        self._card_store = card_store
        self._http = http_client
        self._db = db
        self._user_id = user_id
        self._cancel_event = cancel_event
        self._emit = event_callback
        self._settings = settings
        self._results: dict[str, CardResult] = {}
        self._loops_completed: int = 0
        self._loop_usages: list[LoopUsage] = []

    async def run(self, user_query: str, filters: FilterState) -> list[CardResult]:
        """Run the search loop and return the final top-card list.

        Persists a SearchSession row for the full lifecycle (insert at start,
        update in finally so it always lands regardless of exit path).
        """
        self._loops_completed = 0
        self._loop_usages = []

        session_row = SearchSessionModel(
            user_id=self._user_id,
            query_text=user_query,
            filters=filters.model_dump(),
            status="in_progress",
        )
        self._db.add(session_row)
        await self._db.commit()

        top_cards: list[CardResult] = []
        status = "completed"

        try:
            top_cards = await self._run_loop(user_query, filters)
        except CardsUnavailableError:
            status = "error"
            await self._emit(ErrorMessage(message=_CARDS_LOADING_MESSAGE, recoverable=False))
        except Exception:
            status = "error"
            logger.exception(
                "SearchOrchestrator error search_session_id=%s user_id=%s",
                session_row.id,
                self._user_id,
            )
            await self._emit(ErrorMessage(message=_GENERIC_SEARCH_ERROR_MESSAGE, recoverable=False))
        finally:
            if self._cancel_event.is_set() and status == "completed":
                status = "cancelled"

            search_usage = _build_search_usage(self._loop_usages) if self._loop_usages else None

            final_eval_stats = (
                compute_stats(list(self._results.values())) if self._results else None
            )

            session_row.status = status
            session_row.loops_completed = self._loops_completed
            session_row.total_cards_evaluated = len(self._results)
            session_row.top_cards = [c.model_dump() for c in top_cards]
            session_row.completed_at = datetime.now(UTC)
            session_row.usage_stats = search_usage.model_dump() if search_usage else None
            session_row.total_tokens = search_usage.total_tokens if search_usage else None
            session_row.total_cost_usd = (
                Decimal(str(search_usage.total_cost_usd)) if search_usage else None
            )
            session_row.eval_stats = final_eval_stats.model_dump() if final_eval_stats else None

            if self._results:
                self._db.add_all(
                    [
                        SearchResult(
                            session_id=session_row.id,
                            card_id=cr.id,
                            name=cr.name,
                            mana_cost=cr.mana_cost,
                            type_line=cr.type_line,
                            oracle_text=cr.oracle_text,
                            colors=cr.colors,
                            color_identity=cr.color_identity,
                            cmc=cr.cmc,
                            power=cr.power,
                            toughness=cr.toughness,
                            loyalty=cr.loyalty,
                            image_uris=cr.image_uris.model_dump() if cr.image_uris else None,
                            card_faces=(
                                [f.model_dump() for f in cr.card_faces] if cr.card_faces else None
                            ),
                            power_score=cr.power_score,
                            relevant=cr.relevant,
                            reasoning=cr.reasoning,
                        )
                        for cr in self._results.values()
                    ]
                )

            await self._db.commit()

            if status == "cancelled":
                await self._emit(CancelledMessage())

        return top_cards

    async def _run_loop(self, user_query: str, filters: FilterState) -> list[CardResult]:
        index = await self._card_store.get()
        search = CardSearch(
            index=index,
            judge=DecisionClient(self._http, self._settings),
            ranker=DecisionClient(self._http, self._settings, self._settings.ranking_model),
            writer=SearchWriter(self._http, self._settings, list_tags(index.tag_sizes())),
            settings=self._settings,
            emit=self._emit,
            cancel_event=self._cancel_event,
        )
        try:
            return await search.run(user_query, filters)
        finally:
            self._results = search.results
            self._loop_usages = search.loop_usages
            self._loops_completed = search.rounds_completed
