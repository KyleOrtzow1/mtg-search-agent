import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any, Protocol, cast

from openai import AsyncOpenAI
from pydantic import BaseModel

from app.config import Settings
from app.pricing import calculate_cost
from app.schemas.filters import FilterState
from app.schemas.search import EvalStats
from app.schemas.usage import StageUsage
from app.scryfall.tag_search import fuzzy_search

logger = logging.getLogger(__name__)

_FALLBACK_QUERY_MAX_TERMS = 5

_SYSTEM_PROMPT = """\
You are a Magic: The Gathering search query generator.

Your job is to convert the user's natural language request into Scryfall search syntax.
You have a tag_search tool that fuzzy-searches Scryfall oracle tags (e.g. "ramp", "removal",
"draw", "token-maker"). Use it to find relevant tags to include with the "otag:" prefix.
You may call tag_search multiple times in parallel with different search terms.

The fixed filters listed below are already prepended to every query automatically — do NOT
duplicate them in your output. Generate only the additional Scryfall search terms.

═══════════════════════════════════════════════════════════
SCRYFALL SEARCH SYNTAX REFERENCE
═══════════════════════════════════════════════════════════

BOOLEAN OPERATORS
─────────────────
- All terms are AND-combined by default (all must match).
- Use OR (uppercase) between terms for alternatives: t:fish OR t:bird
- Negate any keyword with a leading hyphen: -t:creature, -o:flying
- Group with parentheses: t:legendary (t:goblin OR t:elf)
- is: has a shorthand negation not: (same as -is:)

COMPARISON OPERATORS
────────────────────
>, <, =, >=, <=, != — used for numeric fields (cmc, power, toughness, etc.)
Example: pow>=8   mv<=3   tou!=*

COLORS & COLOR IDENTITY
───────────────────────
c: / color:       — card's actual colors
id: / identity:   — color identity (for commander deck-building)
ci:               — alias for identity:

Color letters: w u b r g c (colorless) m (multicolor)
Color names: white, blue, black, red, green, colorless, multicolor
Guild/shard/wedge names: azorius, dimir, rakdos, gruul, selesnya, orzhov,
  izzet, golgari, boros, simic, bant, esper, grixis, jund, naya,
  mardu, temur, abzan, jeskai, sultai, chaos, aggression, altruism, growth, artifice

Operators work on color sets:
  c:rg             — red AND green
  color>=uw        — at least white and blue
  id<=esper        — fits inside an Esper commander (⊆ esper)
  c=2              — exactly two colors
  c:m              — multicolor cards
  has:indicator    — has a color indicator

CARD TYPES
──────────────────
t: / type:         — supertype, type, or subtype (partial words OK)
  t:creature       t:instant   t:sorcery   t:enchantment
  t:artifact       t:land      t:planeswalker  t:legendary
  t:merfolk        t:goblin    t:elf       t:dragon

ORACLE TEXT
──────────────────
o: / oracle:       — search oracle text (current wording)
fo: / fulloracle:  — includes reminder text
keyword: / kw:     — keyword ability (flying, trample, vigilance, etc.)
  o:"enters tapped"
  o:~ (~ is a placeholder for the card's own name)
  kw:flying

MANA COST
──────────────────
m: / mana:         — symbols in mana cost (use {W}, {U}, {B}, {R}, {G}, {C},
                     {2/G}, {R/P}, etc.; shorthand G = {G})
mv: / manavalue: / cmc:  — numeric mana value
  mv=3   mv<=2   manavalue:even   manavalue:odd
  m:{G}{U}    m:2WW    m>3WU
devotion:         — mana symbols contributing to devotion
  devotion:{u/b}{u/b}
produces:         — mana the card can produce
  produces=wu
is:hybrid         — contains hybrid mana symbols
is:phyrexian      — contains Phyrexian mana symbols

POWER / TOUGHNESS / LOYALTY
────────────────────────────
pow / power       — power
tou / toughness   — toughness
pt / powtou       — total power+toughness
loy / loyalty     — starting loyalty (planeswalkers)
  pow>=8   tou<=2   pow>tou   loy=3

FORMAT LEGALITY
───────────────
f: / format: / legal:   — legal in a format
banned:                 — banned in a format
restricted:             — restricted in a format

Formats: standard, future, historic, timeless, gladiator, pioneer, modern,
  legacy, pauper, vintage, penny, commander, oathbreaker, standardbrawl,
  brawl, alchemy, paupercommander, duel, oldschool, premodern, predh

  f:commander   f:modern   banned:legacy

is:commander     — can be your commander
is:brawler       — can be your Brawl commander
is:companion     — Companion cards
is:oathbreaker   — can be your Oathbreaker
is:partner       — has any Partner mechanic variant
is:reserved      — on the Reserved List
is:gamechanger   — Commander Gamechanger

RARITY
──────
r: / rarity:     — common, uncommon, rare, mythic, special, bonus
  r:common   r>=rare   rarity:mythic
in:              — ever printed at that rarity: in:rare
new:rarity       — first time printed at this rarity

TAGGER TAGS (most important for functional searches)
────────────────────────────────────────────────────
otag: / oracletag: / function:  — oracle/functional tags from Scryfall Tagger
  otag:ramp   otag:removal   otag:draw   function:token-maker
art: / atag: / arttag:          — art tags (what's depicted)
  art:dragon   art:forest

→ Always use the tag_search tool to discover valid otag: values before using them.

CARD PROPERTIES
───────────────
is:spell         — cast as a spell (not a land)
is:permanent     — permanent card
is:historic      — artifact, legendary, or saga
is:vanilla       — no text box
is:frenchvanilla — only keyword abilities
is:bear          — vanilla 2/2 for 2
is:modal         — modal spell
is:party         — can be in your party
is:manland       — land that becomes a creature
is:transform / tdfc   — double-faced transform
is:mdfc          — modal double-faced card
is:split         — split card
is:flip          — flip card
is:meld          — meld card
is:leveler       — Level Up card

SETS & BLOCKS
─────────────
e: / s: / set: / edition:   — set by code: e:war e:khm
b: / block:                 — block by any set code in block: b:wwk
cn: / number:               — collector number: cn>50
st:                         — set type: st:core st:expansion st:commander
                              st:masters st:funny st:draftinnovation
in:                         — ever appeared in: in:lea in:m15
prints=N / sets=N           — number of printings/sets: prints=1

SPECIAL SYNTAX
──────────────
!name             — exact card name (case-insensitive): !"Lightning Bolt"
name:             — search card names (default for bare words)
/regex/           — regex on type:/t:, oracle:/o:, flavor:/ft:, name:
  t:creature o:/^{T}:/    o:/\\bflies\\b/    name:/\\bizzet\\b/

MISC USEFUL KEYWORDS
────────────────────
is:reprint / not:reprint    — reprints vs. new cards
is:unique                   — only ever in one set
has:watermark               — has an affiliation watermark
a: / artist:                — illustrated by artist
ft: / flavor:               — flavor text search
year: / date:               — release year/date: year<=1994  date>=2015-08-18
game:paper / game:mtgo / game:arena  — available in that environment

═══════════════════════════════════════════════════════════\
"""

_TAG_SEARCH_TOOL: Any = {
    "type": "function",
    "function": {
        "name": "tag_search",
        "description": (
            "Fuzzy-search Scryfall oracle tags by keyword. "
            "Returns matching tag slugs to use with the 'otag:' prefix in Scryfall queries."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Keyword to fuzzy-match against oracle tag names",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
            # strict: True omitted — incompatible with parallel_tool_calls=True (default)
        },
    },
}


class GeneratedQuery(BaseModel):
    query: str
    explanation: str


class _ToolCall(Protocol):
    id: str
    function: Any


def _retry_after_seconds(exc: Exception) -> float | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers is None:
        return None

    retry_after = headers.get("retry-after")
    if retry_after is None:
        return None

    try:
        delay = float(retry_after)
    except ValueError:
        return None
    return delay if delay >= 0 else None


def _fallback_generated_query(user_query: str) -> GeneratedQuery:
    terms = re.findall(r"[a-z0-9]+", user_query.lower())[:_FALLBACK_QUERY_MAX_TERMS]
    if terms:
        query = " ".join(f"(name:{term} OR o:{term})" for term in terms)
    else:
        query = "name:__mtg_search_no_fallback_results__"
    return GeneratedQuery(
        query=query,
        explanation=(
            "Query generation reached its safety limits; using a conservative keyword fallback."
        ),
    )


def build_filter_prefix(filters: FilterState) -> str:
    """Convert a FilterState into a Scryfall query prefix string."""
    parts: list[str] = []
    if filters.colors:
        color_str = "".join(c.value for c in filters.colors).lower()
        if filters.color_filter_mode == "identity":
            parts.append(f"ci<={color_str}")
        else:
            parts.append(f"color<={color_str}")
    if filters.format:
        parts.append(f"legal:{filters.format.value}")
    if filters.max_cmc is not None:
        parts.append(f"cmc<={filters.max_cmc}")
    for card_type in filters.card_types:
        parts.append(f"t:{card_type.value.lower()}")
    return " ".join(parts)


def _build_prompt(
    user_query: str,
    filters: FilterState,
    previous_queries: list[str],
    stats: EvalStats | None,
    hints: list[str],
) -> str:
    parts = [f'User wants: "{user_query}"']

    filter_lines: list[str] = []
    if filters.colors:
        mode = "color identity" if filters.color_filter_mode == "identity" else "color"
        filter_lines.append(f"  - {mode}: {', '.join(c.value for c in filters.colors)}")
    if filters.format:
        filter_lines.append(f"  - Format: {filters.format.value}")
    if filters.max_cmc is not None:
        filter_lines.append(f"  - Max CMC: {filters.max_cmc}")
    if filters.card_types:
        filter_lines.append(f"  - Types: {', '.join(t.value for t in filters.card_types)}")
    if filter_lines:
        parts.append("\nFixed filters already applied (do NOT duplicate):")
        parts.extend(filter_lines)

    if previous_queries:
        parts.append("\nPrevious queries tried (do NOT repeat these exactly):")
        for q in previous_queries:
            parts.append(f"  - {q}")

    if stats is not None:
        parts.append("\nStats from last search pass (JSON):")
        parts.append(stats.model_dump_json(indent=2))

    if hints:
        parts.append("\nRefinement hints from the decision model:")
        for hint in hints:
            parts.append(f"  - {hint}")

    return "\n".join(parts)


async def _dispatch_tag_search(
    tc: _ToolCall,
    tags: list[str],
    settings: Settings,
) -> tuple[str, str]:
    """Execute one tag_search tool call and return (tool_call_id, json_result)."""
    args = json.loads(tc.function.arguments)
    results = fuzzy_search(
        tags=tags,
        query=args["query"],
        threshold=settings.tag_fuzzy_threshold,
        max_results=settings.tag_max_results,
    )
    return tc.id, json.dumps(results)


async def generate_query(
    user_query: str,
    filters: FilterState,
    previous_queries: list[str],
    stats: EvalStats | None,
    hints: list[str],
    tags: list[str],
    client: AsyncOpenAI,
    settings: Settings,
) -> tuple[GeneratedQuery, StageUsage]:
    """Generate the next Scryfall query using the LLM with optional tag_search tool calls."""
    model = settings.query_generator_model
    prompt_tokens = 0
    completion_tokens = 0
    cached_tokens = 0
    call_count = 0

    messages: list = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {
            "role": "user",
            "content": _build_prompt(user_query, filters, previous_queries, stats, hints),
        },
    ]

    def _accumulate_usage(response: object) -> None:
        nonlocal prompt_tokens, completion_tokens, cached_tokens
        usage = getattr(response, "usage", None)
        if usage:
            prompt_tokens += usage.prompt_tokens
            completion_tokens += usage.completion_tokens
            details = getattr(usage, "prompt_tokens_details", None)
            cached_tokens += getattr(details, "cached_tokens", 0) or 0

    def _build_stage_usage() -> StageUsage:
        return StageUsage(
            stage_name="query_generation",
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            cached_tokens=cached_tokens,
            cost_usd=calculate_cost(model, prompt_tokens, completion_tokens, cached_tokens),
            call_count=call_count,
        )

    async def _call_with_retries(
        call_name: str,
        operation: Callable[[], Awaitable[object]],
        validate: Callable[[object], None] | None = None,
    ) -> object | None:
        nonlocal call_count
        max_attempts = settings.query_generator_max_retries + 1
        for attempt in range(1, max_attempts + 1):
            try:
                call_count += 1
                response = await operation()
                _accumulate_usage(response)
                if validate is not None:
                    validate(response)
                return response
            except Exception as exc:
                if attempt == max_attempts:
                    logger.warning(
                        "query_generator %s failed after %d attempts: %s",
                        call_name,
                        max_attempts,
                        exc,
                    )
                    return None

                delay = _retry_after_seconds(exc)
                if delay is None:
                    delay = settings.query_generator_retry_backoff_seconds * (2 ** (attempt - 1))
                logger.warning(
                    "query_generator %s failed on attempt %d/%d, retrying in %.2fs: %s",
                    call_name,
                    attempt,
                    max_attempts,
                    delay,
                    exc,
                )
                if delay > 0:
                    await asyncio.sleep(delay)

        return None

    def _require_parsed_query(response: object) -> None:
        response_any: Any = cast(Any, response)
        result = response_any.choices[0].message.parsed
        if result is None:
            raise ValueError("Query generator LLM returned an empty structured response")

    def _fallback_result() -> tuple[GeneratedQuery, StageUsage]:
        return _fallback_generated_query(user_query), _build_stage_usage()

    # Tool-calling loop: intermediate turns use create(), final turn uses parse().
    # The loop is bounded to keep repeated tool calls from hanging or inflating cost.
    for tool_round in range(1, settings.query_generator_max_tool_rounds + 1):
        resp = await _call_with_retries(
            f"create round {tool_round}",
            lambda: client.chat.completions.create(
                model=model,
                messages=messages,
                tools=[_TAG_SEARCH_TOOL],
                timeout=settings.query_generator_timeout_seconds,
            ),
        )
        if resp is None:
            return _fallback_result()
        resp = cast(Any, resp)

        msg = resp.choices[0].message
        messages.append(msg)  # MUST append before tool results

        if resp.choices[0].finish_reason != "tool_calls":
            messages.pop()
            break

        tool_calls = msg.tool_calls or []
        if not tool_calls:
            logger.warning("query_generator received tool_calls finish reason without tool calls")
            messages.pop()
            break

        # Fan out all parallel tag_search calls concurrently
        tool_results = await asyncio.gather(
            *[_dispatch_tag_search(tc, tags, settings) for tc in tool_calls]
        )
        for tool_call_id, result in tool_results:
            messages.append({"role": "tool", "tool_call_id": tool_call_id, "content": result})
    else:
        logger.warning(
            "query_generator reached max tool-call rounds (%d); forcing final parse",
            settings.query_generator_max_tool_rounds,
        )

    # Final structured parse — no tools= so the model must produce content
    final = await _call_with_retries(
        "final parse",
        lambda: client.beta.chat.completions.parse(
            model=model,
            messages=messages,
            response_format=GeneratedQuery,
            timeout=settings.query_generator_timeout_seconds,
        ),
        validate=_require_parsed_query,
    )
    if final is None:
        return _fallback_result()
    final = cast(Any, final)

    result = final.choices[0].message.parsed
    return result, _build_stage_usage()
