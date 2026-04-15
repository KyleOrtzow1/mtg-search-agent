"""Unit tests for app.search.stats.compute_stats — pure function, no mocking needed."""

import pytest
from app.schemas.card import Card
from app.search.evaluator import CardEvaluation
from app.search.stats import compute_stats


def _card(
    id: str,
    type_line: str = "Creature",
    color_identity: list[str] | None = None,
    cmc: float = 2.0,
) -> Card:
    return Card(
        id=id,
        name=f"Card {id}",
        mana_cost="",
        type_line=type_line,
        oracle_text="",
        colors=color_identity or [],
        color_identity=color_identity or [],
        cmc=cmc,
        image_uris=None,
    )


def _eval(
    card_id: str,
    relevant: bool = True,
    power_score: int = 5,
) -> CardEvaluation:
    return CardEvaluation(
        card_id=card_id,
        card_name=f"Card {card_id}",
        relevant=relevant,
        power_score=power_score,
        reasoning="test",
    )


# ---------------------------------------------------------------------------
# Empty / zero-result cases
# ---------------------------------------------------------------------------


def test_empty_evaluations_returns_zero_counts_and_none_averages() -> None:
    stats = compute_stats(
        evaluations=[],
        cards=[],
        new_count=0,
        cache_hit_count=0,
        total_returned=0,
    )
    assert stats.relevant_count == 0
    assert stats.relevant_percentage == 0.0
    assert stats.avg_score_relevant is None
    assert stats.avg_score_top_10_pct is None
    assert stats.avg_cmc_relevant is None
    assert stats.score_distribution == {"1-3": 0, "4-6": 0, "7-10": 0}
    assert stats.color_distribution == {"W": 0, "U": 0, "B": 0, "R": 0, "G": 0, "C": 0}
    assert stats.type_breakdown == {}


def test_all_irrelevant_returns_none_averages() -> None:
    cards = [_card("a"), _card("b")]
    evals = [_eval("a", relevant=False, power_score=3), _eval("b", relevant=False, power_score=7)]
    stats = compute_stats(evals, cards, new_count=2, cache_hit_count=0, total_returned=2)

    assert stats.relevant_count == 0
    assert stats.relevant_percentage == 0.0
    assert stats.avg_score_relevant is None
    assert stats.avg_score_top_10_pct is None
    assert stats.avg_cmc_relevant is None


# ---------------------------------------------------------------------------
# All relevant
# ---------------------------------------------------------------------------


def test_all_relevant_computes_averages() -> None:
    cards = [_card("a", cmc=2.0), _card("b", cmc=4.0)]
    evals = [_eval("a", relevant=True, power_score=6), _eval("b", relevant=True, power_score=8)]
    stats = compute_stats(evals, cards, new_count=2, cache_hit_count=0, total_returned=2)

    assert stats.relevant_count == 2
    assert stats.relevant_percentage == 1.0
    assert stats.avg_score_relevant == pytest.approx(7.0)
    assert stats.avg_cmc_relevant == pytest.approx(3.0)


# ---------------------------------------------------------------------------
# Mixed relevant / irrelevant
# ---------------------------------------------------------------------------


def test_mixed_splits_correctly() -> None:
    cards = [_card("a"), _card("b"), _card("c")]
    evals = [
        _eval("a", relevant=True, power_score=8),
        _eval("b", relevant=False, power_score=2),
        _eval("c", relevant=True, power_score=4),
    ]
    stats = compute_stats(evals, cards, new_count=3, cache_hit_count=0, total_returned=3)

    assert stats.relevant_count == 2
    assert stats.relevant_percentage == pytest.approx(2 / 3)
    assert stats.avg_score_relevant == pytest.approx(6.0)


# ---------------------------------------------------------------------------
# Top 10% calculation
# ---------------------------------------------------------------------------


def test_top_10_pct_with_exactly_10_cards_picks_one() -> None:
    cards = [_card(str(i)) for i in range(10)]
    evals = [_eval(str(i), relevant=True, power_score=i + 1) for i in range(10)]
    stats = compute_stats(evals, cards, new_count=10, cache_hit_count=0, total_returned=10)

    # top 10% of 10 = 1 card; highest score is 10
    assert stats.avg_score_top_10_pct == pytest.approx(10.0)


def test_top_10_pct_with_one_relevant_card_is_that_card() -> None:
    cards = [_card("a")]
    evals = [_eval("a", relevant=True, power_score=7)]
    stats = compute_stats(evals, cards, new_count=1, cache_hit_count=0, total_returned=1)

    assert stats.avg_score_top_10_pct == pytest.approx(7.0)


# ---------------------------------------------------------------------------
# Score distribution buckets
# ---------------------------------------------------------------------------


def test_score_distribution_boundary_values() -> None:
    cards = [_card(str(i)) for i in range(4)]
    evals = [
        _eval("0", relevant=True, power_score=3),  # 1-3
        _eval("1", relevant=True, power_score=4),  # 4-6
        _eval("2", relevant=True, power_score=6),  # 4-6
        _eval("3", relevant=True, power_score=7),  # 7-10
    ]
    stats = compute_stats(evals, cards, new_count=4, cache_hit_count=0, total_returned=4)

    assert stats.score_distribution == {"1-3": 1, "4-6": 2, "7-10": 1}


# ---------------------------------------------------------------------------
# Color distribution
# ---------------------------------------------------------------------------


def test_colorless_card_counts_as_C() -> None:
    card = _card("a", color_identity=[])
    evals = [_eval("a", relevant=True)]
    stats = compute_stats(evals, [card], new_count=1, cache_hit_count=0, total_returned=1)

    assert stats.color_distribution["C"] == 1
    assert stats.color_distribution["W"] == 0


def test_multicolor_card_increments_each_color() -> None:
    card = _card("a", color_identity=["W", "U"])
    evals = [_eval("a", relevant=True)]
    stats = compute_stats(evals, [card], new_count=1, cache_hit_count=0, total_returned=1)

    assert stats.color_distribution["W"] == 1
    assert stats.color_distribution["U"] == 1
    assert stats.color_distribution["B"] == 0


# ---------------------------------------------------------------------------
# Type breakdown
# ---------------------------------------------------------------------------


def test_multi_type_card_counted_in_both_types() -> None:
    card = _card("a", type_line="Artifact Creature — Golem")
    evals = [_eval("a", relevant=True)]
    stats = compute_stats(evals, [card], new_count=1, cache_hit_count=0, total_returned=1)

    assert stats.type_breakdown.get("Creature") == 1
    assert stats.type_breakdown.get("Artifact") == 1
    assert stats.type_breakdown.get("Instant") is None


def test_type_breakdown_empty_for_no_relevant_cards() -> None:
    card = _card("a", type_line="Creature")
    evals = [_eval("a", relevant=False)]
    stats = compute_stats(evals, [card], new_count=1, cache_hit_count=0, total_returned=1)

    assert stats.type_breakdown == {}


# ---------------------------------------------------------------------------
# Volume metrics pass-through
# ---------------------------------------------------------------------------


def test_volume_metrics_passed_through() -> None:
    stats = compute_stats(
        evaluations=[],
        cards=[],
        new_count=42,
        cache_hit_count=7,
        total_returned=49,
    )
    assert stats.new_cards_evaluated == 42
    assert stats.cache_hit_count == 7
    assert stats.total_returned == 49
