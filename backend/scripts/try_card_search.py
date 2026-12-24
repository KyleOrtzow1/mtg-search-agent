"""Run the search of our own card copy from the command line.

Usage, from backend/:
    uv run python scripts/try_card_search.py --query "free sacrifice outlets"
    uv run python scripts/try_card_search.py --limit 5
    uv run python scripts/try_card_search.py --models typesafe/jev-1.16

Without --query it runs the test searches in evals/searches.json and reports how many of the
labelled cards each search found. Needs an OpenRouter key as DECISION_API_KEY. Every run makes
paid API calls, and the first one also downloads and embeds the cards.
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

_backend_dir = Path(__file__).resolve().parent.parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

_env_file = _backend_dir.parent / ".env"
if _env_file.exists():
    from dotenv import load_dotenv

    load_dotenv(_env_file, override=False)

# Settings() requires a JWT secret, which this script never uses.
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-thirty-two-bytes!!")

from app.cards.index import CardIndex  # noqa: E402
from app.cards.store import CardStore  # noqa: E402
from app.config import Settings, get_settings  # noqa: E402
from app.schemas.filters import FilterState  # noqa: E402
from app.schemas.websocket import ServerMessage  # noqa: E402
from app.search.card_search import CardSearch  # noqa: E402
from app.search.decision_client import DecisionClient  # noqa: E402
from app.search.writer import SearchWriter, WriterCall, list_tags  # noqa: E402
from evals.dataset import EVALS_DIR, TestSearch, load_searches  # noqa: E402

_RESULTS_FILE = EVALS_DIR / ".cache" / "card_search_results.json"


@dataclass(frozen=True)
class Outcome:
    search_id: str
    top: list[str]
    missed: list[str]  # Labelled as doing the job, but never picked for judging
    judged_wrong: list[str]  # Labelled as doing the job, judged as not fitting
    let_in: list[str]  # Labelled as not fitting, judged as fitting
    judged: int
    rounds: int
    cost_usd: float
    seconds: float
    steps: list[tuple[str, float]]
    writer_calls: list[WriterCall]
    cards: list[tuple[str, int, float, float, float]]  # Name, round, does, helps, quality


async def _search(
    query: str, filters: FilterState, index: CardIndex, http: httpx.AsyncClient, settings: Settings
) -> tuple[CardSearch, list[str], float]:
    async def _emit(message: ServerMessage) -> None:
        if message.type == "query_generated":
            print(f"    looking for: {message.query}", flush=True)

    search = CardSearch(
        index=index,
        judge=DecisionClient(http, settings),
        ranker=DecisionClient(http, settings, settings.ranking_model),
        writer=SearchWriter(http, settings, list_tags(index.tag_sizes())),
        settings=settings,
        emit=_emit,
        cancel_event=asyncio.Event(),
    )
    start = time.monotonic()
    top = await search.run(query, filters)
    lines = [f"[{c.power_score:2}] {c.name}: {c.reasoning}" for c in top]
    return search, lines, time.monotonic() - start


def _measure(test: TestSearch, search: CardSearch, top: list[str], seconds: float) -> Outcome:
    fits = {r.name: r.relevant for r in search.results.values()}
    return Outcome(
        search_id=test.id,
        top=top,
        missed=[n for n in test.does if n not in fits],
        judged_wrong=[n for n in test.does if fits.get(n) is False],
        let_in=[n for n in test.neither if fits.get(n)],
        judged=len(fits),
        rounds=search.rounds_completed,
        cost_usd=sum(u.total_cost_usd for u in search.loop_usages),
        seconds=seconds,
        steps=search.timings,
        writer_calls=search.writer.calls,
        cards=[
            (j.score.card.name, j.round_number, j.score.does, j.score.helps, j.quality)
            for j in search.judgments
        ],
    )


def _print_times(search: CardSearch) -> None:
    print("  Time by step: " + ", ".join(f"{step} {s:.1f} s" for step, s in search.timings))
    for call in search.writer.calls:
        speed = call.output_tokens / call.seconds if call.seconds else 0
        print(
            f"  Writing call: {call.seconds:.1f} s on {call.host}, {call.input_tokens} tokens in "
            f"({call.cached_tokens} cached), {call.output_tokens} out, {speed:.0f} out per second"
        )


def _print_summary(model: str, tests: list[TestSearch], outcomes: list[Outcome]) -> None:
    wanted = sum(len(t.does) for t in tests)
    missed = sum(len(o.missed) for o in outcomes)
    wrong = sum(len(o.judged_wrong) for o in outcomes)
    seconds = sorted(o.seconds for o in outcomes)
    print(f"\n{model}: {len(outcomes)} searches")
    print(f"  Labelled cards it looked at   {(wanted - missed) / wanted:6.1%} of {wanted}")
    print(f"  Labelled cards in the results {(wanted - missed - wrong) / wanted:6.1%}")
    print(f"  Wrong cards let in            {sum(len(o.let_in) for o in outcomes):4d}")
    print(f"  Cards judged per search       {sum(o.judged for o in outcomes) / len(outcomes):.0f}")
    print(f"  Rounds per search             {sum(o.rounds for o in outcomes) / len(outcomes):.1f}")
    print(
        f"  Cost per search               ${sum(o.cost_usd for o in outcomes) / len(outcomes):.4f}"
    )
    print(f"  Median time                   {seconds[len(seconds) // 2]:.1f} s")


async def main() -> int:
    parser = argparse.ArgumentParser(description="Try the search of our own card copy.")
    parser.add_argument("--query", help="Run one search and print its results")
    parser.add_argument(
        "--models",
        nargs="+",
        help="Decision models to judge with. JUDGE+RANKER uses the second to rate and rank",
    )
    parser.add_argument("--limit", type=int, help="Only run the first N test searches")
    parser.add_argument("--every", type=int, default=1, help="Only run every Nth test search")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.decision_api_key:
        print("Set DECISION_API_KEY in .env first.", file=sys.stderr)
        return 1

    report: dict[str, list[dict[str, object]]] = {}
    async with httpx.AsyncClient(timeout=30.0) as http:
        store = CardStore(http, settings)
        start = time.monotonic()
        await store.load_saved()
        await store.refresh()
        index = await store.get()
        meaning = "with" if index.vectors is not None else "WITHOUT"
        print(f"{len(index)} cards ready in {time.monotonic() - start:.0f} s, {meaning} meaning")

        default = f"{settings.decision_model}+{settings.ranking_model}"
        for model in args.models or [default]:
            judge, _, ranker = model.partition("+")
            model_settings = settings.model_copy(
                update={"decision_model": judge, "ranking_model": ranker}
            )
            if args.query:
                search, top, seconds = await _search(
                    args.query, FilterState(), index, http, model_settings
                )
                cost = sum(u.total_cost_usd for u in search.loop_usages)
                print("\n".join(top))
                _print_times(search)
                print(f"{model}: {len(search.results)} judged, {seconds:.1f} s, ${cost:.4f}")
                continue

            tests = load_searches()[:: args.every][: args.limit]
            outcomes: list[Outcome] = []
            for test in tests:
                print(f"\n{test.query}")
                search, top, seconds = await _search(
                    test.query, test.filters, index, http, model_settings
                )
                outcomes.append(_measure(test, search, top, seconds))
                print("\n".join(f"  {line}" for line in top[:10]))
                _print_times(search)
                cost = outcomes[-1].cost_usd
                print(f"  {outcomes[-1].judged} judged, {seconds:.1f} s, ${cost:.4f}")
                print(f"  never looked at: {', '.join(outcomes[-1].missed) or 'none'}", flush=True)
            _print_summary(model, tests, outcomes)
            report[model] = [asdict(o) for o in outcomes]

    if report:
        _RESULTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        _RESULTS_FILE.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nFull results are in {_RESULTS_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
