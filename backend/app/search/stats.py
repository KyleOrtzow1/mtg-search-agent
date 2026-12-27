from app.schemas.card import CardResult
from app.schemas.search import EvalStats

_KNOWN_COLORS = ("W", "U", "B", "R", "G", "C")
_KNOWN_TYPES = (
    "Creature",
    "Instant",
    "Sorcery",
    "Enchantment",
    "Artifact",
    "Planeswalker",
    "Land",
)


def compute_stats(
    results: list[CardResult], total_returned: int | None = None, cache_hit_count: int = 0
) -> EvalStats:
    """Summarize judged cards. Averages are None when no card is relevant.

    Pass the volume figures for one round of a live search. Without them, the results are
    treated as a whole search.
    """
    relevant = [r for r in results if r.relevant]
    relevant_count = len(relevant)
    relevant_percentage = relevant_count / len(results) if results else 0.0

    # Score metrics — only over relevant cards
    avg_score_relevant: float | None = None
    avg_score_top_10_pct: float | None = None
    if relevant:
        scores = [r.power_score for r in relevant]
        avg_score_relevant = sum(scores) / len(scores)
        top_n = max(1, len(scores) // 10)
        top_scores = sorted(scores, reverse=True)[:top_n]
        avg_score_top_10_pct = sum(top_scores) / len(top_scores)

    score_distribution: dict[str, int] = {"1-3": 0, "4-6": 0, "7-10": 0}
    for r in relevant:
        if r.power_score <= 3:
            score_distribution["1-3"] += 1
        elif r.power_score <= 6:
            score_distribution["4-6"] += 1
        else:
            score_distribution["7-10"] += 1

    # Characteristic metrics
    avg_cmc_relevant: float | None = None
    if relevant:
        avg_cmc_relevant = sum(c.cmc for c in relevant) / len(relevant)

    color_distribution: dict[str, int] = {c: 0 for c in _KNOWN_COLORS}
    for card in relevant:
        if card.color_identity:
            for color in card.color_identity:
                if color in color_distribution:
                    color_distribution[color] += 1
        else:
            color_distribution["C"] += 1

    type_breakdown: dict[str, int] = {}
    for card in relevant:
        for type_word in _KNOWN_TYPES:
            if type_word in card.type_line:
                type_breakdown[type_word] = type_breakdown.get(type_word, 0) + 1

    return EvalStats(
        total_returned=len(results) if total_returned is None else total_returned,
        new_cards_evaluated=len(results),
        cache_hit_count=cache_hit_count,
        relevant_count=relevant_count,
        relevant_percentage=relevant_percentage,
        avg_score_relevant=avg_score_relevant,
        avg_score_top_10_pct=avg_score_top_10_pct,
        score_distribution=score_distribution,
        avg_cmc_relevant=avg_cmc_relevant,
        color_distribution=color_distribution,
        type_breakdown=type_breakdown,
    )
