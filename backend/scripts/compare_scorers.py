"""Compare card-scoring models on the labelled test searches in evals/searches.json.

Usage, from backend/:
    uv run python scripts/compare_scorers.py --estimate
    uv run python scripts/compare_scorers.py
    uv run python scripts/compare_scorers.py --models typesafe/jev-1.16 current

Needs an OpenRouter key as DECISION_API_KEY in the repository's top-level .env.
"current" is the scorer the live site uses today and needs OPENAI_API_KEY.
This makes paid API calls. --estimate prints the expected cost and makes none.
"""

import argparse
import asyncio
import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx
from openai import AsyncOpenAI

_backend_dir = Path(__file__).resolve().parent.parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

_env_file = _backend_dir.parent / ".env"
if _env_file.exists():
    from dotenv import load_dotenv

    load_dotenv(_env_file, override=False)

# Settings() requires a JWT secret, which this script never uses.
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-thirty-two-bytes!!")

from app.config import Settings, get_settings  # noqa: E402
from app.pricing import PRICING, calculate_cost  # noqa: E402
from app.schemas.card import Card  # noqa: E402
from app.search.decision_client import DecisionClient  # noqa: E402
from app.search.evaluator import evaluate_batch  # noqa: E402
from app.search.scorer import (  # noqa: E402
    Fit,
    build_input,
    build_scoring_questions,
    order_by_fit,
    rank_finalists,
    score_cards,
)
from evals.dataset import EVALS_DIR, TestSearch, load_cards, load_searches  # noqa: E402
from evals.metrics import SearchMetrics, measure, summarize  # noqa: E402

CURRENT = "current"
DEFAULT_MODELS = [
    CURRENT,
    "typesafe/jev-1.16",
    "openai/gpt-6-luna-decisions",
    "google/gemini-decision-2",
    "perplexity/pplx-decider-v1.2",
    "liquid/d1.3-ultra",
    "nvidia/nemotron-3.5-decision-8b",
]
_RESULTS_FILE = EVALS_DIR / ".cache" / "results.json"
_CHARS_PER_TOKEN = 4  # Rough English average, only used by --estimate


@dataclass(frozen=True)
class Outcome:
    search_id: str
    predicted: dict[str, Fit]
    by_fit: list[str]  # Order from the fit score alone
    ranked: list[str]  # Order after the side-by-side comparison
    unscored: list[str]
    cost_usd: float
    seconds: float


async def _run_decision_model(
    search: TestSearch, cards: list[Card], client: DecisionClient, settings: Settings
) -> Outcome:
    start = time.monotonic()
    scored = await score_cards(search.query, cards, search.checks, client, settings)
    ranking = await rank_finalists(search.query, scored.scores, client, settings)
    by_fit = order_by_fit(scored.scores, settings.ranking_does_before_helps)
    return Outcome(
        search_id=search.id,
        predicted={s.card.name: s.fit for s in scored.scores},
        by_fit=[s.card.name for s in by_fit],
        ranked=[s.card.name for s in ranking.ranked],
        unscored=[c.name for c in scored.unscored],
        cost_usd=scored.usage.cost_usd + ranking.usage.cost_usd,
        seconds=time.monotonic() - start,
    )


async def _run_current(
    search: TestSearch, cards: list[Card], openai: AsyncOpenAI, settings: Settings
) -> Outcome:
    """Today's scorer. It has no "helps", so every relevant card counts as "does"."""
    start = time.monotonic()
    size = settings.evaluation_batch_size
    batches = [cards[i : i + size] for i in range(0, len(cards), size)]
    results = await asyncio.gather(
        *[evaluate_batch(b, search.query, openai, settings) for b in batches]
    )
    names = {c.id: c.name for c in cards}
    evaluations = {names[e.card_id]: e for evs, _ in results for e in evs if e.card_id in names}
    kept = [name for name, e in evaluations.items() if e.relevant]
    ranked = sorted(kept, key=lambda name: -evaluations[name].power_score)
    return Outcome(
        search_id=search.id,
        predicted={n: Fit.does if e.relevant else Fit.neither for n, e in evaluations.items()},
        by_fit=ranked,
        ranked=ranked,
        unscored=[c.name for c in cards if c.name not in evaluations],
        cost_usd=sum(usage.cost_usd for _, usage in results),
        seconds=time.monotonic() - start,
    )


def _estimate_cost(model: str, searches: list[TestSearch], cards: dict[str, Card]) -> float:
    """Input cost of the fit questions, plus as much again for the comparisons."""
    chars = 0
    for search in searches:
        pool = [cards[n] for n in search.card_names]
        chars += len(build_input(search.query, pool))
        questions = build_scoring_questions(pool, search.checks)
        chars += sum(len(json.dumps(q.to_payload())) for q in questions)
    return calculate_cost(model, 2 * chars // _CHARS_PER_TOKEN, 0)


def _print_report(model: str, searches: list[TestSearch], outcomes: list[Outcome]) -> None:
    by_id = {s.id: s for s in searches}

    def results(ranked: str) -> list[SearchMetrics]:
        return [measure(by_id[o.search_id], o.predicted, getattr(o, ranked)) for o in outcomes]

    final = summarize(results("ranked"))
    fit_only = summarize(results("by_fit"))
    unscored = sum(len(o.unscored) for o in outcomes)
    seconds = sorted(o.seconds for o in outcomes)
    print(f"\n{model}")
    print(f"  Good cards kept         {final.fits_kept:6.1%}")
    print(f"  Wrong cards let in      {final.others_kept:6.1%}")
    print(f"  Exact label right       {final.label_accuracy:6.1%}")
    print(
        f"  Better card ranked first {final.pairs_right:5.1%}"
        f"  ({fit_only.pairs_right:.1%} without the comparison step)"
    )
    print(f"  Ranking score (nDCG)    {final.ndcg:6.3f}  ({fit_only.ndcg:.3f} without it)")
    print(f"  Cards it couldn't judge {unscored:4d}")
    print(f"  Cost                    ${sum(o.cost_usd for o in outcomes):.4f}")
    print(f"  Median time per search  {seconds[len(seconds) // 2]:.2f} s")


async def main() -> int:
    parser = argparse.ArgumentParser(description="Compare card-scoring models.")
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    parser.add_argument("--limit", type=int, help="Only run the first N searches")
    parser.add_argument("--estimate", action="store_true", help="Print the cost and stop")
    args = parser.parse_args()

    settings = get_settings()
    searches = load_searches()[: args.limit]
    decision_models = [m for m in args.models if m != CURRENT]

    async with httpx.AsyncClient(timeout=30.0) as http:
        cards = await load_cards(searches, http)

        if args.estimate:
            print(f"{len(searches)} searches, {sum(len(s.card_names) for s in searches)} labels")
            for model in decision_models:
                if model not in PRICING:
                    print(f"  {model}: no price in app/pricing.py")
                    continue
                print(f"  {model}: about ${_estimate_cost(model, searches, cards):.4f}")
            return 0

        if decision_models and not settings.decision_api_key:
            print("Set DECISION_API_KEY in .env to test decision models.", file=sys.stderr)
            return 1
        if CURRENT in args.models and not settings.openai_api_key:
            print("Set OPENAI_API_KEY in .env, or leave out 'current'.", file=sys.stderr)
            return 1

        report: dict[str, list[dict[str, object]]] = {}
        for model in args.models:
            outcomes: list[Outcome] = []
            # One search at a time, so the timings match a single visitor's wait.
            for search in searches:
                pool = [cards[name] for name in sorted(search.card_names)]
                if model == CURRENT:
                    async with AsyncOpenAI(api_key=settings.openai_api_key) as openai:
                        outcomes.append(await _run_current(search, pool, openai, settings))
                else:
                    model_settings = settings.model_copy(update={"decision_model": model})
                    client = DecisionClient(http, model_settings)
                    outcomes.append(await _run_decision_model(search, pool, client, model_settings))
                if len(outcomes) == 1 and len(outcomes[0].unscored) == len(pool):
                    # A bad key, no credit or an unavailable model would fail every search.
                    outcomes.clear()
                    break
            if not outcomes:
                print(f"\n{model}: skipped, it couldn't judge any card in the first search")
                continue
            _print_report(model, searches, outcomes)
            report[model] = [asdict(o) for o in outcomes]

    _RESULTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    _RESULTS_FILE.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nEvery judgment is in {_RESULTS_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
