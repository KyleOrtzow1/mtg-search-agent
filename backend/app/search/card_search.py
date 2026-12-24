"""Search our own copy of the cards until no new card can break into the top results.

Each round ranks every card in the game for free and has a decision model judge the most
promising ones it hasn't seen. The ranking learns from every judgment, so rounds keep going
while the writing model, which is much slower, works out where else to look. The search stops
when the writing model's newest ideas add nothing to the top and a spot-check of overlooked
cards agrees.
"""

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace

import numpy as np

from app.cards.embeddings import embed
from app.cards.index import Angle, CardIndex, Scores, Vector, pick_cards
from app.config import Settings
from app.schemas.card import Card, CardResult
from app.schemas.filters import FilterState
from app.schemas.usage import LoopUsage, StageUsage
from app.schemas.websocket import (
    CardsFoundMessage,
    DecisionMessage,
    EvaluationBatchMessage,
    EvaluationCompleteMessage,
    EvaluationProgressMessage,
    LoopStartedMessage,
    QueryGeneratedMessage,
    SearchCompleteMessage,
    SearchStartedMessage,
    ServerMessage,
)
from app.search.decision_client import DecisionClient, DecisionError, DecisionUsage
from app.search.model_api import ModelAPIError
from app.search.scorer import CardScore, Fit, rank_finalists, rate_quality, score_cards
from app.search.stats import compute_stats
from app.search.writer import JudgedCard, RoundReport, SearchWriter, fallback_angle

logger = logging.getLogger(__name__)

_REASONS_PER_CALL = 10
_CARDS_SHOWN_TO_WRITER = 15
_LEARNED_ROUND = "More cards like the best ones so far"

_WAITING_REASON = {
    Fit.does: "Does what you asked.",
    Fit.helps: "Helps you do it.",
    Fit.neither: "Doesn't do what you asked.",
}


@dataclass(frozen=True)
class Judgment:
    position: int  # In the card index
    score: CardScore
    quality: float  # 0 to 1, how good it is at the job. 0 if it doesn't fit.
    round_number: int = 0

    @property
    def fits(self) -> bool:
        return self.score.fit is not Fit.neither

    @property
    def points(self) -> int:
        """The 1 to 10 score shown on the site. Cards that only help stay in the lower half."""
        if not self.fits:
            return 1
        # A card the model wasn't sure about can't score as high as a clear fit.
        if self.score.fit is Fit.does:
            return round(6 + 4 * self.quality * self.score.fit_score)
        return round(2 + 3 * self.quality)

    def to_result(self, points: int | None = None, reason: str | None = None) -> CardResult:
        return CardResult(
            **self.score.card.model_dump(),
            power_score=self.points if points is None else points,
            relevant=self.fits,
            reasoning=reason or _WAITING_REASON[self.score.fit],
        )


def order_judgments(judgments: list[Judgment], does_before_helps: bool) -> list[Judgment]:
    """Rough order of the cards that fit, best first."""
    return sorted(
        (j for j in judgments if j.fits),
        key=lambda j: (
            does_before_helps and j.score.fit is not Fit.does,
            -j.quality * j.score.fit_score,
            -j.score.fit_score,
            j.score.card.name,
        ),
    )


@dataclass
class CardSearch:
    index: CardIndex
    judge: DecisionClient
    ranker: DecisionClient  # Rates the cards that fit and orders the best ones
    writer: SearchWriter
    settings: Settings
    emit: Callable[[ServerMessage], Awaitable[None]]
    cancel_event: asyncio.Event
    # Filled in as the search runs, so a caller can keep partial results after a failure.
    results: dict[str, CardResult] = field(default_factory=dict)
    loop_usages: list[LoopUsage] = field(default_factory=list)
    rounds_completed: int = 0
    # (step, seconds) in the order the steps ran.
    timings: list[tuple[str, float]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._judged: dict[int, Judgment] = {}
        self._angles: list[Angle] = []
        self._earlier: Scores = np.zeros(len(self.index), np.float32)  # Every angle so far, merged
        self._writing: asyncio.Task[list[Angle]] | None = None
        self._spent: dict[str, DecisionUsage] = {}  # By decision model, for this round
        self._judge_limit = asyncio.Semaphore(self.settings.decision_max_concurrency)

    async def run(self, user_query: str, filters: FilterState) -> list[CardResult]:
        start = time.monotonic()
        try:
            return await self._run(user_query, filters)
        finally:
            self._close_usage()
            logger.info(
                "Search took %.1f s: %s",
                time.monotonic() - start,
                ", ".join(f"{step} {seconds:.1f}" for step, seconds in self.timings),
            )

    @contextmanager
    def _timed(self, step: str) -> Iterator[None]:
        start = time.monotonic()
        try:
            yield
        finally:
            self.timings.append((step, time.monotonic() - start))

    async def _run(self, user_query: str, filters: FilterState) -> list[CardResult]:
        await self.emit(SearchStartedMessage(max_loops=self.settings.card_search_max_rounds))
        allowed = self.index.filter_mask(filters)
        if int(allowed.sum()) <= self.settings.card_search_judge_all_limit:
            await self._judge_everything(user_query, allowed)
        else:
            try:
                await self._look_everywhere(user_query, filters, allowed)
            finally:
                if self._writing is not None:
                    self._writing.cancel()

        top = await self._finish(user_query)
        if not self.cancel_event.is_set():
            await self.emit(SearchCompleteMessage(top_cards=top, total_loops=self.rounds_completed))
        return top

    # --- Finding cards ---

    async def _judge_everything(self, user_query: str, allowed: np.ndarray) -> None:
        chosen = [int(i) for i in np.flatnonzero(allowed)]
        await self.emit(LoopStartedMessage(iteration=1))
        await self.emit(
            QueryGeneratedMessage(
                query="Every card your filters allow", explanation=f"{len(chosen)} cards"
            )
        )
        with self._timed("round 1 judge"):
            await self._judge_round(user_query, chosen, len(chosen))
        self.rounds_completed = 1

    async def _look_everywhere(
        self, user_query: str, filters: FilterState, allowed: np.ndarray
    ) -> None:
        """Judge promising cards in rounds, while the writing model works in the background."""
        max_rounds = self.settings.card_search_max_rounds
        pool = int(allowed.sum())
        # The player's own words need no writing, so judging starts at once.
        angles = [fallback_angle(user_query)]
        self._start_writing(lambda: self.writer.plan(user_query, filters))
        has_ideas = False  # Whether this round uses a reply from the writing model
        replies_used = 0

        for number in range(1, max_rounds + 1):
            if self.cancel_event.is_set():
                break
            before = self._top_positions()
            with self._timed(f"round {number} rank"):
                chosen = await self._rank(angles, allowed, has_ideas)
            if not chosen and not has_ideas:
                has_ideas = True
                angles = await self._take_angles()
                chosen = await self._rank(angles, allowed, has_ideas)
            await self.emit(LoopStartedMessage(iteration=number))
            await self.emit(
                QueryGeneratedMessage(
                    query="; ".join(a.name for a in angles) or _LEARNED_ROUND,
                    explanation=f"Ranked {pool} cards",
                )
            )
            with self._timed(f"round {number} judge"):
                await self._judge_round(user_query, chosen, pool)
            self.rounds_completed = number
            entered = len(self._top_positions() - before)

            done = False
            if has_ideas:
                replies_used += 1
                # The first reply is the plan, and the rest are rethinks.
                if entered == 0 and replies_used > self.settings.card_search_min_rethinks:
                    with self._timed("spot-check"):
                        await self._judge_cards(user_query, self._spot_check_sample(allowed))
                    entered = len(self._top_positions() - before)
                    done = entered == 0
                if not done and number < max_rounds:
                    report = self._report()
                    self._start_writing(
                        lambda r=report: self.writer.rethink(user_query, filters, r)
                    )

            done = done or number == max_rounds
            await self.emit(
                DecisionMessage(
                    should_continue=not done,
                    reasoning=f"{entered} new cards reached the top "
                    f"{self.settings.card_search_top_size}.",
                )
            )
            if done:
                break
            # Keep judging cards like the winners until that stops paying off or ideas arrive.
            has_ideas = entered == 0 or self._writing is None or self._writing.done()
            angles = await self._take_angles() if has_ideas else []
            self._close_usage()

    def _start_writing(self, write: Callable[[], Awaitable[list[Angle]]]) -> None:
        async def _write() -> list[Angle]:
            with self._timed("writing (in background)"):
                return await write()

        self._writing = asyncio.create_task(_write())

    async def _take_angles(self) -> list[Angle]:
        """Wait for the writing model. Without its ideas, the search goes on from what it knows."""
        writing, self._writing = self._writing, None
        if writing is None:
            return []
        try:
            with self._timed("waiting for writing"):
                angles = await writing
        except ModelAPIError as exc:
            logger.warning("Could not write search angles: %s", exc)
            return []
        self._angles += angles
        return angles

    def _report(self) -> RoundReport:
        best = self._ordered()[:_CARDS_SHOWN_TO_WRITER]
        misses = sorted(
            (j for j in self._judged.values() if not j.fits), key=lambda j: -j.score.fit_score
        )
        return RoundReport(
            tried=self._angles,
            best=[j.score.card for j in best],
            misses=[j.score.card for j in misses[:_CARDS_SHOWN_TO_WRITER]],
        )

    async def _rank(self, angles: list[Angle], allowed: np.ndarray, has_ideas: bool) -> list[int]:
        """Rank every card, then pick the best ones not judged yet."""
        vectors = await self._vectors([a.meaning for a in angles])
        judged = {p: j.points / 10 if j.fits else 0.0 for p, j in self._judged.items()}

        def _rank_all() -> tuple[list[Scores], Scores]:
            new = [
                self.index.rank_angle(a, v, allowed) for a, v in zip(angles, vectors, strict=True)
            ]
            return new, self.index.rank_learned(judged, allowed)

        new, learned = await asyncio.to_thread(_rank_all)
        # Earlier angles keep counting, so cards they ranked just out of reach get their turn.
        chosen = self._pick_unjudged(
            [*new, learned, self._earlier],
            self.settings.card_search_planned_cards
            if has_ideas
            else self.settings.card_search_round_cards,
        )
        self._earlier = np.sum([*new, self._earlier], axis=0)
        return chosen

    async def _vectors(self, meanings: list[str]) -> list[Vector | None]:
        wanted = [m for m in meanings if m]
        if self.index.vectors is None or not wanted:
            return [None] * len(meanings)
        try:
            rows = iter(await embed(wanted, self.writer.http, self.settings))
        except ModelAPIError as exc:
            logger.warning("Could not embed the search, so skipping meaning: %s", exc)
            return [None] * len(meanings)
        return [next(rows) if m else None for m in meanings]

    def _pick_unjudged(self, rankings: list[Scores], limit: int) -> list[int]:
        seen = np.fromiter(self._judged, dtype=np.int64, count=len(self._judged))
        open_rankings: list[Scores] = []
        for ranking in rankings:
            copy = ranking.copy()
            copy[seen] = 0
            open_rankings.append(copy)
        return pick_cards(open_rankings, limit)

    def _spot_check_sample(self, allowed: np.ndarray) -> list[int]:
        """Random cards the search passed over: half were ranked low, half never matched."""
        size = self.settings.card_search_spot_check_cards
        matched = self._earlier > 0
        left = allowed.copy()
        left[list(self._judged)] = False
        ranked_low = [int(i) for i in np.flatnonzero(left & matched)]
        unmatched = [int(i) for i in np.flatnonzero(left & ~matched)]
        half = min(size // 2, len(ranked_low))
        return random.sample(ranked_low, half) + random.sample(
            unmatched, min(size - half, len(unmatched))
        )

    # --- Judging cards ---

    async def _judge_round(self, user_query: str, chosen: list[int], pool: int) -> int:
        cards = [self.index.cards[i] for i in chosen]
        await self.emit(
            CardsFoundMessage(
                total_returned=pool, new_cards=len(cards), cached=len(self._judged), cards=cards
            )
        )
        new = await self._judge_cards(user_query, chosen, report_progress=True)
        if chosen and not new and not self.cancel_event.is_set():
            raise DecisionError("The decision model could not judge any card this round")

        stats = compute_stats(
            [j.to_result() for j in new],
            total_returned=pool,
            cache_hit_count=len(self._judged) - len(new),
        )
        await self.emit(EvaluationCompleteMessage(stats=stats))
        return len(new)

    async def _judge_cards(
        self, user_query: str, chosen: list[int], report_progress: bool = False
    ) -> list[Judgment]:
        size = self.settings.decision_cards_per_call
        read = 0

        async def _judge(batch: list[int]) -> list[Judgment]:
            nonlocal read
            async with self._judge_limit:
                if self.cancel_event.is_set():
                    return []
                judgments = await self._judge_batch(user_query, batch)
            for judgment in judgments:
                self._judged[judgment.position] = judgment
                self.results[judgment.score.card.id] = judgment.to_result()
            read += len(batch)
            await self.emit(EvaluationBatchMessage(results=[j.to_result() for j in judgments]))
            if report_progress:
                await self.emit(
                    EvaluationProgressMessage(cards_evaluated=read, total_cards=len(chosen))
                )
            return judgments

        batches = [chosen[i : i + size] for i in range(0, len(chosen), size)]
        return [j for js in await asyncio.gather(*[_judge(b) for b in batches]) for j in js]

    async def _judge_batch(self, user_query: str, batch: list[int]) -> list[Judgment]:
        """Judge fit for a few cards, then rate only the ones that fit."""
        cards: dict[str, int] = {self.index.cards[i].id: i for i in batch}
        found: list[Card] = [self.index.cards[i] for i in batch]
        scored = await score_cards(user_query, found, [], self.judge, self.settings)
        self._spend(self.judge, scored.usage)

        fitting = [s for s in scored.scores if s.fit is not Fit.neither]
        qualities = [0.5] * len(fitting)
        if fitting:
            try:
                qualities, usage = await rate_quality(user_query, fitting, self.ranker)
                self._spend(self.ranker, usage)
            except DecisionError as exc:
                logger.warning("Could not rate %d cards: %s", len(fitting), exc)
        quality = {s.card.id: q for s, q in zip(fitting, qualities, strict=True)}
        return [
            Judgment(cards[s.card.id], s, quality.get(s.card.id, 0.0), self.rounds_completed + 1)
            for s in scored.scores
        ]

    @property
    def judgments(self) -> list[Judgment]:
        return list(self._judged.values())

    def _ordered(self) -> list[Judgment]:
        return order_judgments(self.judgments, self.settings.ranking_does_before_helps)

    def _top_positions(self) -> set[int]:
        return {j.position for j in self._ordered()[: self.settings.card_search_top_size]}

    # --- Final order and reasons ---

    async def _second_look(self, user_query: str) -> list[Judgment]:
        """Have the ranking model check the best cards again. Returns the ones that still fit."""
        candidates = self._ordered()
        size = self.settings.ranking_second_look
        if self.ranker.model == self.judge.model or not size or self.cancel_event.is_set():
            return candidates
        by_id = {j.score.card.id: j for j in candidates[:size]}
        with self._timed("second look"):
            scored = await score_cards(
                user_query,
                [j.score.card for j in by_id.values()],
                [],
                self.ranker,
                self.settings,
            )
        self._spend(self.ranker, scored.usage)
        # A card the model couldn't check keeps its first judgment.
        for score in scored.scores:
            checked = replace(by_id[score.card.id], score=score)
            by_id[score.card.id] = checked
            self._judged[checked.position] = checked
            self.results[score.card.id] = checked.to_result()
        rejected = [j.to_result() for j in by_id.values() if not j.fits]
        if rejected:
            await self.emit(EvaluationBatchMessage(results=rejected))
        return order_judgments(list(by_id.values()), self.settings.ranking_does_before_helps)

    async def _finish(self, user_query: str) -> list[CardResult]:
        finalists = (await self._second_look(user_query))[: self.settings.ranking_finalists]
        if not finalists:
            return []
        if self.cancel_event.is_set():
            return [self.results[j.score.card.id] for j in finalists]

        with self._timed("final order"):
            ranking = await rank_finalists(
                user_query, [j.score for j in finalists], self.ranker, self.settings
            )
        self._spend(self.ranker, ranking.usage)
        by_id = {j.score.card.id: j for j in finalists}
        ranked = [by_id[s.card.id] for s in ranking.ranked]
        # Hand out the same points again in the final order, so the two never disagree.
        points = sorted((j.points for j in finalists), reverse=True)

        def show(reasons: dict[str, str]) -> list[CardResult]:
            shown = [
                j.to_result(p, reasons.get(j.score.card.id))
                for j, p in zip(ranked, points, strict=True)
            ]
            self.results.update({r.id: r for r in shown})
            return shown

        await self.emit(EvaluationBatchMessage(results=show({})))
        with self._timed("reasons"):
            reasons = await self._explain(user_query, ranked)
        top = show(reasons)
        await self.emit(EvaluationBatchMessage(results=top))
        return top

    async def _explain(self, user_query: str, ranked: list[Judgment]) -> dict[str, str]:
        async def _explain_some(some: list[Judgment]) -> dict[str, str]:
            try:
                return await self.writer.explain(
                    user_query, [JudgedCard(j.score.card, j.score.fit) for j in some]
                )
            except ModelAPIError as exc:
                logger.warning("Could not write reasons for %d cards: %s", len(some), exc)
                return {}

        parts = [
            ranked[i : i + _REASONS_PER_CALL] for i in range(0, len(ranked), _REASONS_PER_CALL)
        ]
        replies = await asyncio.gather(*[_explain_some(p) for p in parts])
        return {card_id: reason for reply in replies for card_id, reason in reply.items()}

    # --- Cost ---

    def _spend(self, client: DecisionClient, usage: DecisionUsage) -> None:
        self._spent[client.model] = self._spent.get(client.model, DecisionUsage()) + usage

    def _close_usage(self) -> None:
        """Record what was spent since the last call as one round."""
        spent, self._spent = self._spent, {}
        stages = [
            self.writer.take_usage(),
            *(
                StageUsage(
                    stage_name="evaluation",
                    model=model,
                    prompt_tokens=used.input_tokens,
                    completion_tokens=0,
                    total_tokens=used.input_tokens,
                    cached_tokens=used.cached_tokens,
                    cost_usd=used.cost_usd,
                    call_count=used.call_count,
                )
                for model, used in spent.items()
            ),
        ]
        prompt = sum(s.prompt_tokens for s in stages)
        completion = sum(s.completion_tokens for s in stages)
        self.loop_usages.append(
            LoopUsage(
                loop_number=len(self.loop_usages) + 1,
                stages=stages,
                total_prompt_tokens=prompt,
                total_completion_tokens=completion,
                total_tokens=prompt + completion,
                total_cost_usd=sum(s.cost_usd for s in stages),
            )
        )
