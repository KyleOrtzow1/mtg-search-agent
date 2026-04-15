from app.schemas.card import Card
from app.schemas.search import EvalStats
from app.search.evaluator import CardEvaluation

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
    evaluations: list[CardEvaluation],
    cards: list[Card],
    new_count: int,
    cache_hit_count: int,
    total_returned: int,
) -> EvalStats:
    """Compute search statistics from a batch of card evaluations.

    Pure function — no LLM, no async, fully deterministic.
    Average fields are None when there are zero relevant cards.
    """
    relevant = [e for e in evaluations if e.relevant]
    relevant_count = len(relevant)
    relevant_percentage = relevant_count / len(evaluations) if evaluations else 0.0

    # Score metrics — only over relevant cards
    avg_score_relevant: float | None = None
    avg_score_top_10_pct: float | None = None
    if relevant:
        scores = [e.power_score for e in relevant]
        avg_score_relevant = sum(scores) / len(scores)
        top_n = max(1, len(scores) // 10)
        top_scores = sorted(scores, reverse=True)[:top_n]
        avg_score_top_10_pct = sum(top_scores) / len(top_scores)

    score_distribution: dict[str, int] = {"1-3": 0, "4-6": 0, "7-10": 0}
    for e in relevant:
        if e.power_score <= 3:
            score_distribution["1-3"] += 1
        elif e.power_score <= 6:
            score_distribution["4-6"] += 1
        else:
            score_distribution["7-10"] += 1

    # Characteristic metrics — join evaluations back to Card data
    card_map = {c.id: c for c in cards}
    relevant_cards = [card_map[e.card_id] for e in relevant if e.card_id in card_map]

    avg_cmc_relevant: float | None = None
    if relevant_cards:
        avg_cmc_relevant = sum(c.cmc for c in relevant_cards) / len(relevant_cards)

    color_distribution: dict[str, int] = {c: 0 for c in _KNOWN_COLORS}
    for card in relevant_cards:
        if card.color_identity:
            for color in card.color_identity:
                if color in color_distribution:
                    color_distribution[color] += 1
        else:
            color_distribution["C"] += 1

    type_breakdown: dict[str, int] = {}
    for card in relevant_cards:
        for type_word in _KNOWN_TYPES:
            if type_word in card.type_line:
                type_breakdown[type_word] = type_breakdown.get(type_word, 0) + 1

    return EvalStats(
        total_returned=total_returned,
        new_cards_evaluated=new_count,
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
