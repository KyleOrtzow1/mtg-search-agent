"""Compare a model's judgments with the hand labels. Pure functions, no I/O."""

import math
from dataclasses import dataclass

from app.search.scorer import Fit

from evals.dataset import TestSearch

_GAIN = {Fit.does: 2.0, Fit.helps: 1.0, Fit.neither: 0.0}


@dataclass(frozen=True)
class SearchMetrics:
    """Counts rather than ratios, so totals weigh every label equally."""

    labels: int
    labels_right: int  # Exact does / helps / neither match
    fits: int
    fits_kept: int  # Cards that fit and were kept
    others: int
    others_kept: int  # Cards that don't fit but were kept
    pairs: int
    pairs_right: int  # "This card should beat that one"
    ndcg: float


def true_labels(search: TestSearch) -> dict[str, Fit]:
    return (
        dict.fromkeys(search.does, Fit.does)
        | dict.fromkeys(search.helps, Fit.helps)
        | dict.fromkeys(search.neither, Fit.neither)
    )


def _dcg(gains: list[float]) -> float:
    return sum(gain / math.log2(i + 2) for i, gain in enumerate(gains))


def measure(search: TestSearch, predicted: dict[str, Fit], ranked: list[str]) -> SearchMetrics:
    """`ranked` holds the kept card names, best first. A card missing from `predicted` is wrong."""
    truth = true_labels(search)
    kept = set(ranked)
    fits = [n for n, fit in truth.items() if fit is not Fit.neither]
    others = [n for n, fit in truth.items() if fit is Fit.neither]
    position = {name: i for i, name in enumerate(ranked)}
    last = len(ranked)

    ideal = _dcg(sorted((_GAIN[fit] for fit in truth.values()), reverse=True))
    return SearchMetrics(
        labels=len(truth),
        labels_right=sum(predicted.get(n) is fit for n, fit in truth.items()),
        fits=len(fits),
        fits_kept=sum(n in kept for n in fits),
        others=len(others),
        others_kept=sum(n in kept for n in others),
        pairs=len(search.better),
        # A dropped card sits below every kept one. Two dropped cards count as wrong.
        pairs_right=sum(
            position.get(winner, last) < position.get(loser, last)
            for winner, loser in search.better
        ),
        ndcg=_dcg([_GAIN[truth[n]] for n in ranked]) / ideal,
    )


@dataclass(frozen=True)
class Summary:
    label_accuracy: float
    fits_kept: float
    others_kept: float
    pairs_right: float
    ndcg: float


def summarize(results: list[SearchMetrics]) -> Summary:
    def ratio(part: int, whole: int) -> float:
        return part / whole if whole else 0.0

    return Summary(
        label_accuracy=ratio(sum(r.labels_right for r in results), sum(r.labels for r in results)),
        fits_kept=ratio(sum(r.fits_kept for r in results), sum(r.fits for r in results)),
        others_kept=ratio(sum(r.others_kept for r in results), sum(r.others for r in results)),
        pairs_right=ratio(sum(r.pairs_right for r in results), sum(r.pairs for r in results)),
        ndcg=sum(r.ndcg for r in results) / len(results) if results else 0.0,
    )
