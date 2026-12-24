"""Unit tests for app.search.stats.compute_stats, a pure function."""

import pytest
from app.schemas.card import CardResult
from app.search.stats import compute_stats


def _result(
    relevant: bool = True,
    power_score: int = 5,
    type_line: str = "Creature",
    color_identity: list[str] | None = None,
    cmc: float = 2.0,
) -> CardResult:
    return CardResult(
        id="a",
        name="Card",
        mana_cost="",
        type_line=type_line,
        oracle_text="",
        colors=color_identity or [],
        color_identity=color_identity or [],
        cmc=cmc,
        image_uris=None,
        relevant=relevant,
        power_score=power_score,
        reasoning="test",
    )


def test_no_results_gives_zero_counts_and_none_averages() -> None:
    stats = compute_stats([])
    assert stats.relevant_count == 0
    assert stats.relevant_percentage == 0.0
    assert stats.avg_score_relevant is None
    assert stats.avg_score_top_10_pct is None
    assert stats.avg_cmc_relevant is None
    assert stats.score_distribution == {"1-3": 0, "4-6": 0, "7-10": 0}
    assert stats.color_distribution == {"W": 0, "U": 0, "B": 0, "R": 0, "G": 0, "C": 0}
    assert stats.type_breakdown == {}


def test_all_irrelevant_returns_none_averages() -> None:
    stats = compute_stats([_result(False, 3), _result(False, 7)])
    assert stats.relevant_count == 0
    assert stats.relevant_percentage == 0.0
    assert stats.avg_score_relevant is None
    assert stats.avg_score_top_10_pct is None
    assert stats.avg_cmc_relevant is None
    assert stats.type_breakdown == {}


def test_all_relevant_computes_averages() -> None:
    stats = compute_stats([_result(True, 6, cmc=2.0), _result(True, 8, cmc=4.0)])
    assert stats.relevant_count == 2
    assert stats.relevant_percentage == 1.0
    assert stats.avg_score_relevant == pytest.approx(7.0)
    assert stats.avg_cmc_relevant == pytest.approx(3.0)


def test_mixed_splits_correctly() -> None:
    stats = compute_stats([_result(True, 8), _result(False, 2), _result(True, 4)])
    assert stats.relevant_count == 2
    assert stats.relevant_percentage == pytest.approx(2 / 3)
    assert stats.avg_score_relevant == pytest.approx(6.0)


@pytest.mark.parametrize(("scores", "expected"), [(range(1, 11), 10.0), ([7], 7.0)])
def test_top_10_pct_uses_at_least_one_card(scores: list[int], expected: float) -> None:
    stats = compute_stats([_result(True, s) for s in scores])
    assert stats.avg_score_top_10_pct == pytest.approx(expected)


def test_score_distribution_boundary_values() -> None:
    stats = compute_stats([_result(True, s) for s in (3, 4, 6, 7)])
    assert stats.score_distribution == {"1-3": 1, "4-6": 2, "7-10": 1}


def test_colorless_card_counts_as_C() -> None:
    stats = compute_stats([_result(color_identity=[])])
    assert stats.color_distribution["C"] == 1
    assert stats.color_distribution["W"] == 0


def test_multicolor_card_increments_each_color() -> None:
    stats = compute_stats([_result(color_identity=["W", "U"])])
    assert stats.color_distribution["W"] == 1
    assert stats.color_distribution["U"] == 1
    assert stats.color_distribution["B"] == 0


def test_multi_type_card_counted_in_both_types() -> None:
    stats = compute_stats([_result(type_line="Artifact Creature — Golem")])
    assert stats.type_breakdown == {"Creature": 1, "Artifact": 1}


def test_volume_covers_the_whole_search_unless_given() -> None:
    whole = compute_stats([_result()])
    assert (whole.total_returned, whole.new_cards_evaluated, whole.cache_hit_count) == (1, 1, 0)
    one_round = compute_stats([_result()], total_returned=49, cache_hit_count=7)
    assert (one_round.total_returned, one_round.new_cards_evaluated) == (49, 1)
    assert one_round.cache_hit_count == 7
