import logging

from openai import AsyncOpenAI
from pydantic import BaseModel

from app.config import Settings
from app.pricing import calculate_cost
from app.schemas.search import EvalStats
from app.schemas.usage import StageUsage

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are deciding whether to continue or stop an iterative Magic: The Gathering card search.

You will receive:
- The user's original search query
- Current loop number
- Full statistics from the latest evaluation pass (JSON)
- A delta summary showing what changed vs. the previous loop (if available)

Decide should_continue=true if another loop could meaningfully improve results.
Decide should_continue=false if:
- The search has converged (high relevance %, good scores, new loops keep finding cached cards)
- Results already satisfy the query well
- Diminishing returns are clear from the delta

When continuing, provide specific refinement_hints to guide the next query.

═══════════════════════════════════════════════════════════
STATISTICS FIELD REFERENCE
═══════════════════════════════════════════════════════════

VOLUME METRICS
──────────────
total_returned        — Total cards Scryfall returned for this loop's query. A low number
                        (e.g. <20) means the query was too narrow; a very high number (>175,
                        which is Scryfall's max page size) means it was truncated and the
                        query may be too broad.
new_cards_evaluated   — Cards in this loop that had NOT been seen in any previous loop and
                        were sent to the evaluator LLM. Indicates how much new ground this
                        query covered.
cache_hit_count       — Cards Scryfall returned that were already evaluated in a prior loop.
                        A high ratio of cache hits to total_returned means the query is
                        overlapping heavily with previous searches — diminishing returns.

RELEVANCE METRICS
─────────────────
relevant_count        — Number of new cards the evaluator judged as relevant to the user's
                        query this loop. Does not include cached cards.
relevant_percentage   — relevant_count / new_cards_evaluated (0.0–1.0). High values (>0.6)
                        mean the query is well-targeted. Low values (<0.2) suggest the query
                        is pulling in many off-topic cards and needs refinement.

SCORE METRICS  (computed over relevant cards only; null if relevant_count == 0)
─────────────────────────────────────────────────────────────────────────────────
avg_score_relevant    — Mean power score (1–10) across all relevant cards this loop. Scores
                        reflect how well each card fits the user's specific request, not
                        generic card power. Higher is better; scores ≥7 are strong matches.
avg_score_top_10_pct  — Mean power score of the top 10% of relevant cards by score (minimum
                        1 card). Indicates the ceiling quality of the best results found.
                        If this is already 9–10, further loops are unlikely to improve quality.
score_distribution    — Bucket counts for relevant cards:
                          "1-3"  — weak or marginal fits
                          "4-6"  — moderate fits
                          "7-10" — strong fits
                        A distribution skewed toward 7-10 means results are already good.

CARD CHARACTERISTIC METRICS  (relevant cards only; null if relevant_count == 0)
─────────────────────────────────────────────────────────────────────────────────
avg_cmc_relevant      — Average converted mana cost (mana value) of relevant cards. Useful
                        for detecting if the query is drifting into the wrong part of the
                        mana curve relative to the user's request.
color_distribution    — Count of relevant cards containing each color (W/U/B/R/G/C). A card
                        contributes to each color in its color identity. Colorless cards
                        count under "C". Helps detect if results are skewing off-color.
type_breakdown        — Count of relevant cards by card type (Creature, Instant, Sorcery,
                        Enchantment, Artifact, Planeswalker, Land). Helps verify the result
                        mix matches what the user asked for (e.g. "draw spells" should be
                        heavy on Instants/Sorceries, not Creatures).
═══════════════════════════════════════════════════════════\
"""


class SearchDecision(BaseModel):
    should_continue: bool
    reasoning: str
    refinement_hints: list[str]


def _compute_delta(current: EvalStats, prev: EvalStats) -> str:
    lines: list[str] = []
    delta_relevant = current.relevant_count - prev.relevant_count
    lines.append(
        f"Relevant card count: {delta_relevant:+d}"
        f" (was {prev.relevant_count}, now {current.relevant_count})"
    )
    if current.avg_score_relevant is not None and prev.avg_score_relevant is not None:
        delta_score = current.avg_score_relevant - prev.avg_score_relevant
        lines.append(
            f"Avg relevance score: {delta_score:+.2f}"
            f" (was {prev.avg_score_relevant:.2f}, now {current.avg_score_relevant:.2f})"
        )
    lines.append(f"New cards evaluated this loop: {current.new_cards_evaluated}")
    lines.append(f"Cache hits (already scored): {current.cache_hit_count}")
    return "\n".join(lines)


def _build_prompt(
    user_query: str,
    stats: EvalStats,
    loop_number: int,
    prev_stats: EvalStats | None,
) -> str:
    parts = [
        f'Original search query: "{user_query}"',
        f"Loop #: {loop_number}",
        "",
        "Current search statistics (JSON):",
        stats.model_dump_json(indent=2),
    ]
    if prev_stats is not None:
        parts += [
            "",
            "Delta from previous loop:",
            _compute_delta(stats, prev_stats),
        ]
    return "\n".join(parts)


async def decide(
    user_query: str,
    stats: EvalStats,
    loop_number: int,
    prev_stats: EvalStats | None,
    client: AsyncOpenAI,
    settings: Settings,
) -> tuple[SearchDecision, StageUsage]:
    """Ask the LLM whether to continue the search loop."""
    model = settings.query_generator_model
    response = await client.beta.chat.completions.parse(
        model=model,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": _build_prompt(user_query, stats, loop_number, prev_stats)},
        ],
        response_format=SearchDecision,
    )

    prompt_tokens = 0
    completion_tokens = 0
    cached_tokens = 0
    if response.usage:
        prompt_tokens = response.usage.prompt_tokens
        completion_tokens = response.usage.completion_tokens
        details = getattr(response.usage, "prompt_tokens_details", None)
        cached_tokens = getattr(details, "cached_tokens", 0) or 0

    stage_usage = StageUsage(
        stage_name="decision",
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
        cached_tokens=cached_tokens,
        cost_usd=calculate_cost(model, prompt_tokens, completion_tokens, cached_tokens),
        call_count=1,
    )

    result = response.choices[0].message.parsed
    if result is None:
        logger.error("Decision LLM returned None, defaulting to stop")
        return SearchDecision(
            should_continue=False,
            reasoning="LLM returned an empty response",
            refinement_hints=[],
        ), stage_usage
    return result, stage_usage
