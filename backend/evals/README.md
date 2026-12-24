# Test searches

`searches.json` holds 41 searches with hand-labelled cards. They decide which model judges
cards, and show whether a change made results better or worse.

Each search has:

- `does`: cards that do what the search asks for
- `helps`: cards that don't do it but clearly help, such as a tutor that finds one
- `neither`: tempting wrong answers, often strong cards that miss the point
- `better`: `[winner, loser]` pairs where the first card should rank higher
- `checks`: yes/no questions about each card.

The labels are a first draft. Correct any you disagree with: they define what "best" means.
"Better" never considers a card's price in money.

## Compare models

From `backend/`:

```bash
uv run python scripts/compare_scorers.py --estimate   # expected cost, no paid calls
uv run python scripts/compare_scorers.py              # paid calls, needs DECISION_API_KEY
```

`DECISION_API_KEY` goes in the `.env` file at the top of the repository. It is an
[OpenRouter key](https://openrouter.ai/settings/keys). To pay through fal instead, use a fal key
and add `DECISION_PROVIDER=fal`. `--models` takes any decision model on OpenRouter, but
`--estimate` only knows the prices listed in `app/pricing.py`.

Card text comes from Scryfall once and is cached in `evals/.cache/` with the results.

This only tests judging cards that were already found.

## Try the whole search

```bash
uv run python scripts/try_card_search.py --query "free sacrifice outlets"
uv run python scripts/try_card_search.py --limit 5
uv run python scripts/try_card_search.py --models typesafe/jev-1.16+google/gemini-decision-2 google/gemini-decision-2
```

Without `--query` it runs the test searches and reports how many labelled cards each one found.
These are paid calls, and need an OpenRouter key. The first run also downloads and embeds the
cards into `backend/data/cards/`.

## Change the ranking rule

By default, every card that does the job ranks above every card that only helps. Set
`RANKING_DOES_BEFORE_HELPS=false` to let a great helper beat a weak card that does it.
