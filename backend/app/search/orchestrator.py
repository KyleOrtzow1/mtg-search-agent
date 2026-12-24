import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.search_result import SearchResult
from app.models.search_session import SearchSession as SearchSessionModel
from app.schemas.card import Card, CardResult
from app.schemas.filters import FilterState
from app.schemas.search import EvalStats
from app.schemas.usage import LoopUsage, ModelUsageSummary, SearchUsage, StageUsage
from app.schemas.websocket import (
    CancelledMessage,
    DecisionMessage,
    ErrorMessage,
    EvaluationBatchMessage,
    EvaluationCompleteMessage,
    EvaluationProgressMessage,
    LoopStartedMessage,
    QueryGeneratedMessage,
    ScryfallResultsMessage,
    SearchCompleteMessage,
    SearchStartedMessage,
    ServerMessage,
)
from app.scryfall.client import ScryfallClient
from app.scryfall.exceptions import ScryfallError
from app.search.decision import decide
from app.search.evaluator import CardEvaluation, evaluate_batch
from app.search.query_generator import build_filter_prefix, generate_query
from app.search.stats import compute_stats, compute_stats_from_card_results

logger = logging.getLogger(__name__)

_GENERIC_SEARCH_ERROR_MESSAGE = "Search failed due to an internal error. Please try again."


def _aggregate_eval_batches(batch_usages: list[StageUsage], model: str) -> StageUsage:
    """Merge per-batch StageUsage objects into one evaluation stage total."""
    prompt = sum(u.prompt_tokens for u in batch_usages)
    completion = sum(u.completion_tokens for u in batch_usages)
    cached = sum(u.cached_tokens for u in batch_usages)
    return StageUsage(
        stage_name="evaluation",
        model=model,
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=prompt + completion,
        cached_tokens=cached,
        cost_usd=sum(u.cost_usd for u in batch_usages),
        call_count=sum(u.call_count for u in batch_usages),
    )


def _empty_evaluation_usage(model: str) -> StageUsage:
    return StageUsage(
        stage_name="evaluation",
        model=model,
        prompt_tokens=0,
        completion_tokens=0,
        total_tokens=0,
        cost_usd=0.0,
        call_count=0,
    )


def _build_loop_usage(
    loop_number: int,
    query_usage: StageUsage,
    eval_usage: StageUsage,
    decision_usage: StageUsage,
) -> LoopUsage:
    stages = [query_usage, eval_usage, decision_usage]
    prompt = sum(s.prompt_tokens for s in stages)
    completion = sum(s.completion_tokens for s in stages)
    return LoopUsage(
        loop_number=loop_number,
        stages=stages,
        total_prompt_tokens=prompt,
        total_completion_tokens=completion,
        total_tokens=prompt + completion,
        total_cost_usd=sum(s.cost_usd for s in stages),
    )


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
    """Drives the full iterative MTG card search loop.

    Injected dependencies keep this class testable without FastAPI or WebSocket.
    The event_callback decouples progress emission from transport — the WS handler
    provides a callback that serializes and sends ServerMessage objects.
    """

    def __init__(
        self,
        scryfall_client: ScryfallClient,
        openai_client: AsyncOpenAI,
        db: AsyncSession,
        user_id: UUID,
        cancel_event: asyncio.Event,
        event_callback: Callable[[ServerMessage], Awaitable[None]],
        tags: list[str],
        settings: Settings,
    ) -> None:
        self._scryfall = scryfall_client
        self._openai = openai_client
        self._db = db
        self._user_id = user_id
        self._cancel_event = cancel_event
        self._emit = event_callback
        self._tags = tags
        self._settings = settings
        self._cache: dict[str, CardResult] = {}
        self._loops_completed: int = 0
        self._total_evaluated: int = 0
        self._loop_usages: list[LoopUsage] = []

    async def run(self, user_query: str, filters: FilterState) -> list[CardResult]:
        """Run the search loop and return the final top-card list.

        Persists a SearchSession row for the full lifecycle (insert at start,
        update in finally so it always lands regardless of exit path).
        """
        self._loops_completed = 0
        self._total_evaluated = 0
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
                compute_stats_from_card_results(list(self._cache.values())) if self._cache else None
            )

            session_row.status = status
            session_row.loops_completed = self._loops_completed
            session_row.total_cards_evaluated = self._total_evaluated
            session_row.top_cards = [c.model_dump() for c in top_cards]
            session_row.completed_at = datetime.now(UTC)
            session_row.usage_stats = search_usage.model_dump() if search_usage else None
            session_row.total_tokens = search_usage.total_tokens if search_usage else None
            session_row.total_cost_usd = (
                Decimal(str(search_usage.total_cost_usd)) if search_usage else None
            )
            session_row.eval_stats = final_eval_stats.model_dump() if final_eval_stats else None

            if self._cache:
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
                        for cr in self._cache.values()
                    ]
                )

            await self._db.commit()

            if status == "cancelled":
                await self._emit(CancelledMessage())

        return top_cards

    async def _run_loop(self, user_query: str, filters: FilterState) -> list[CardResult]:
        await self._emit(SearchStartedMessage(max_loops=self._settings.max_search_loops))

        previous_queries: list[str] = []
        prev_stats: EvalStats | None = None
        hints: list[str] = []

        for loop_num in range(1, self._settings.max_search_loops + 1):
            if self._cancel_event.is_set():
                break

            await self._emit(LoopStartedMessage(iteration=loop_num))

            # --- Query generation ---
            generated, query_usage = await generate_query(
                user_query=user_query,
                filters=filters,
                previous_queries=previous_queries,
                stats=prev_stats,
                hints=hints,
                tags=self._tags,
                client=self._openai,
                settings=self._settings,
            )
            filter_prefix = build_filter_prefix(filters)
            # The parentheses keep an OR in the generated query from escaping the filters.
            full_query = (
                f"{filter_prefix} ({generated.query})" if filter_prefix else generated.query
            )
            previous_queries.append(full_query)
            await self._emit(
                QueryGeneratedMessage(query=full_query, explanation=generated.explanation)
            )

            # --- Scryfall search ---
            try:
                scryfall_cards: list[Card] = await self._scryfall.search(full_query, self._settings)
            except ScryfallError as exc:
                logger.warning("Scryfall error in loop %d: %s", loop_num, exc)
                await self._emit(ErrorMessage(message=f"Scryfall error: {exc}", recoverable=True))
                break

            new_cards = [c for c in scryfall_cards if c.id not in self._cache]
            cache_hits = [c for c in scryfall_cards if c.id in self._cache]
            cards_to_evaluate = new_cards[: self._settings.max_evaluated_cards_per_loop]
            skipped_by_cap = len(new_cards) - len(cards_to_evaluate)
            if skipped_by_cap > 0:
                logger.info(
                    "Evaluation cap skipped %d new cards in loop %d",
                    skipped_by_cap,
                    loop_num,
                )

            await self._emit(
                ScryfallResultsMessage(
                    total_returned=len(scryfall_cards),
                    new_cards=len(cards_to_evaluate),
                    cached=len(cache_hits),
                    cards=cards_to_evaluate,
                )
            )

            # --- Batch evaluation (bounded parallelism) ---
            # All batches are scheduled, but the semaphore limits concurrent paid
            # LLM calls and cancellation skips queued batches before they start.
            batch_size = self._settings.evaluation_batch_size
            total_new = len(cards_to_evaluate)
            batches = [
                cards_to_evaluate[i : i + batch_size] for i in range(0, total_new, batch_size)
            ]
            eval_semaphore = asyncio.Semaphore(self._settings.evaluation_max_concurrency)
            evaluated_so_far = 0

            async def _run_batch(
                batch: list[Card],
                _total: int = total_new,
                _semaphore: asyncio.Semaphore = eval_semaphore,
            ) -> tuple[list[CardEvaluation], StageUsage]:
                nonlocal evaluated_so_far
                async with _semaphore:
                    if self._cancel_event.is_set():
                        return [], _empty_evaluation_usage(self._settings.evaluation_model)
                    evs, batch_usage = await evaluate_batch(
                        batch, user_query, self._openai, self._settings
                    )

                # Merge Card + CardEvaluation → CardResult and add to cache
                card_map = {c.id: c for c in batch}
                merged: list[CardResult] = []
                for ev in evs:
                    if ev.card_id in card_map:
                        card = card_map[ev.card_id]
                        self._cache[ev.card_id] = CardResult(
                            **card.model_dump(),
                            power_score=ev.power_score,
                            relevant=ev.relevant,
                            reasoning=ev.reasoning,
                        )
                        merged.append(self._cache[ev.card_id])

                evaluated_so_far += len(batch)
                self._total_evaluated += len(evs)

                await self._emit(EvaluationBatchMessage(results=merged))
                await self._emit(
                    EvaluationProgressMessage(
                        cards_evaluated=evaluated_so_far,
                        total_cards=_total,
                    )
                )
                return evs, batch_usage

            nested = await asyncio.gather(*[_run_batch(b) for b in batches])
            all_evaluations: list[CardEvaluation] = [ev for evs, _ in nested for ev in evs]
            eval_usage = _aggregate_eval_batches(
                [u for _, u in nested], self._settings.evaluation_model
            )

            # --- Stats ---
            stats = compute_stats(
                evaluations=all_evaluations,
                cards=cards_to_evaluate,
                new_count=len(cards_to_evaluate),
                cache_hit_count=len(cache_hits),
                total_returned=len(scryfall_cards),
            )
            await self._emit(EvaluationCompleteMessage(stats=stats))
            self._loops_completed = loop_num

            # --- Stop/continue decision ---
            decision, decision_usage = await decide(
                user_query=user_query,
                stats=stats,
                loop_number=loop_num - 1,
                prev_stats=prev_stats,
                client=self._openai,
                settings=self._settings,
            )
            await self._emit(
                DecisionMessage(
                    should_continue=decision.should_continue,
                    reasoning=decision.reasoning,
                )
            )

            self._loop_usages.append(
                _build_loop_usage(loop_num, query_usage, eval_usage, decision_usage)
            )

            prev_stats = stats
            hints = decision.refinement_hints

            if not decision.should_continue:
                break

        top_cards = self._compute_top_cards()
        if not self._cancel_event.is_set():
            await self._emit(
                SearchCompleteMessage(top_cards=top_cards, total_loops=self._loops_completed)
            )
        return top_cards

    def _compute_top_cards(self) -> list[CardResult]:
        """Return all perfect (10/10) cards plus fill up to top_cards_to_display."""
        relevant = [c for c in self._cache.values() if c.relevant]
        perfect = [c for c in relevant if c.power_score == 10]
        non_perfect = sorted(
            [c for c in relevant if c.power_score < 10],
            key=lambda c: c.power_score,
            reverse=True,
        )
        slots = max(0, self._settings.top_cards_to_display - len(perfect))
        return perfect + non_perfect[:slots]
