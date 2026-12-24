"""The writing model's three jobs in a card search: plan it, rethink it, explain the results."""

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from app.cards.index import Angle
from app.config import Settings
from app.pricing import calculate_cost
from app.schemas.card import Card
from app.schemas.filters import FilterState
from app.schemas.usage import StageUsage
from app.search.model_api import OPENROUTER_URL, ModelAPIError, post_json
from app.search.scorer import Fit, describe_card

logger = logging.getLogger(__name__)

_MIN_TAG_CARDS = 3

_ANGLE_RULES = """\
Each angle is one way to find cards. Make the angles really different from each other: other \
mechanics, other wordings, other card types, cards that do it and cards that help do it.
- name: 2 to 6 plain words a player would understand, such as "Free sacrifice outlets".
- meaning: one or two sentences written like the rules text of an ideal card for this angle.
- wordings: 1 to 4 short phrases exactly as they would appear in Oracle rules text. Write ~ for \
the card's own name.
- tags: up to 6 tags copied exactly from the tag list. Prefer narrow tags over broad ones. Use an \
empty list if none fit.
- cards: up to 12 real card names that fit this angle. Include niche ones, not just famous ones.
- types: only if every card for this angle must have one of these words in its type line, \
otherwise an empty list.
- max_mana_value, min_power, min_toughness: only if the search asks for it, otherwise null."""

_PLAN_PROMPT = f"""\
You plan searches of a database holding every Magic: The Gathering card. The goal is to find the \
best cards in the whole game for what the player asked, including obscure ones.

Work out what the player means, then write 3 angles for the focus you are given. Someone else \
covers the other focus.
{_ANGLE_RULES}

The player's filters are applied for you. Never use a card's price in money.

Tag list:
"""

_RETHINK_PROMPT = f"""\
You improve a search of a database holding every Magic: The Gathering card. You get what the \
player asked, the angles tried so far, the best cards found, and some that were judged not to fit.

Study why the best cards are good and what is missing. Then write 3 new angles for the focus you \
are given. Someone else covers the other focus. Don't repeat an angle, and don't list cards \
already shown.
{_ANGLE_RULES}

Tag list:
"""

_REASONS_PROMPT = """\
You explain Magic: The Gathering search results. For each card, write one plain sentence of at \
most 22 words saying why it fits what the player asked. Use only the rules text given. Mention a \
low mana cost or an extra benefit when that is what sets it apart. If the card only helps, say \
how. Every card was already checked and fits, so never say that it doesn't. If it comes with a \
condition or a limit, just state it, such as "only while it is suspended". Don't start with the \
card's name, don't repeat the search, and never mention price in money, scores or ranks. Return \
one entry per card, using its number."""


# Two short replies written at once arrive in half the time of one long one.
_PLAN_FOCUSES = (
    "Cards that do exactly what was asked, in the most direct wordings and with the closest tags.",
    "Cards that do it in unusual ways or on other card types, and cards that help do it.",
)
_RETHINK_FOCUSES = (
    "Cards likely to beat the best cards so far at the same job.",
    "Kinds of cards that do the job but that nobody has looked for yet.",
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _AngleReply(_Strict):
    name: str
    meaning: str
    wordings: list[str]
    tags: list[str]
    cards: list[str]
    types: list[str]
    max_mana_value: float | None
    min_power: float | None
    min_toughness: float | None


class _AnglesReply(_Strict):
    angles: list[_AngleReply]


class _Reason(_Strict):
    number: int
    reason: str


class _ReasonsReply(_Strict):
    reasons: list[_Reason]


@dataclass(frozen=True)
class RoundReport:
    """What the writer needs to know to look somewhere new."""

    tried: list[Angle]
    best: list[Card]
    misses: list[Card]


@dataclass(frozen=True)
class JudgedCard:
    card: Card
    fit: Fit


@dataclass(frozen=True)
class WriterCall:
    """One request, kept to explain where a search's time went."""

    host: str
    seconds: float
    input_tokens: int
    cached_tokens: int
    output_tokens: int


@dataclass
class _Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    cost_usd: float = 0.0
    call_count: int = 0


def _describe_filters(filters: FilterState) -> str:
    lines: list[str] = []
    if filters.colors:
        kind = "color identity" if filters.color_filter_mode == "identity" else "colors"
        lines.append(f"{kind} within {', '.join(c.value for c in filters.colors)}")
    if filters.format:
        lines.append(f"legal in {filters.format.value}")
    if filters.max_cmc is not None:
        lines.append(f"mana value {filters.max_cmc} or less")
    if filters.card_types:
        lines.append(f"types: {' and '.join(t.value for t in filters.card_types)}")
    return "; ".join(lines) or "none"


def list_tags(sizes: dict[str, int]) -> list[str]:
    """Tags worth offering. Leaves out tags for named card cycles and nearly empty ones."""
    return [
        slug for slug, n in sizes.items() if n >= _MIN_TAG_CARDS and not slug.startswith("cycle")
    ]


def fallback_angle(user_query: str) -> Angle:
    """Search for the player's own words when the writing model can't be reached."""
    return Angle(name="Your own words", meaning=user_query, wordings=[user_query])


@dataclass
class SearchWriter:
    http: httpx.AsyncClient
    settings: Settings
    tags: list[str]
    calls: list[WriterCall] = field(default_factory=list, init=False)
    _usage: _Usage = field(default_factory=_Usage, init=False)

    def take_usage(self) -> StageUsage:
        """Return what was spent since the last call."""
        used, self._usage = self._usage, _Usage()
        return StageUsage(
            stage_name="query_generation",
            model=self.settings.writer_model,
            prompt_tokens=used.input_tokens,
            completion_tokens=used.output_tokens,
            total_tokens=used.input_tokens + used.output_tokens,
            cached_tokens=used.cached_tokens,
            cost_usd=used.cost_usd,
            call_count=used.call_count,
        )

    async def plan(self, user_query: str, filters: FilterState) -> list[Angle]:
        prompt = f"The player asked for: {user_query}\nFilters: {_describe_filters(filters)}"
        return await self._write_angles(_PLAN_PROMPT, prompt, _PLAN_FOCUSES)

    async def rethink(
        self, user_query: str, filters: FilterState, report: RoundReport
    ) -> list[Angle]:
        def cards(found: list[Card]) -> str:
            return "\n\n".join(describe_card(c) for c in found) or "(none)"

        tried = "\n".join(
            f"- {a.name}: {a.meaning} [tags: {', '.join(a.tags) or 'none'}]" for a in report.tried
        )
        prompt = (
            f"The player asked for: {user_query}\nFilters: {_describe_filters(filters)}\n\n"
            f"Angles tried:\n{tried}\n\n"
            f"Best cards so far, best first:\n{cards(report.best)}\n\n"
            f"Judged not to fit:\n{cards(report.misses)}"
        )
        return await self._write_angles(_RETHINK_PROMPT, prompt, _RETHINK_FOCUSES)

    async def explain(self, user_query: str, cards: list[JudgedCard]) -> dict[str, str]:
        """One reason per card id. Cards the model skipped are left out."""
        described = "\n\n".join(
            f"[Card {i}] ({'does it' if j.fit is Fit.does else 'only helps'})\n"
            f"{describe_card(j.card)}"
            for i, j in enumerate(cards, start=1)
        )
        reply = await self._ask(
            _REASONS_PROMPT, f"The player asked for: {user_query}\n\n{described}", _ReasonsReply
        )
        return {
            cards[r.number - 1].card.id: r.reason.strip()
            for r in reply.reasons
            if 1 <= r.number <= len(cards) and r.reason.strip()
        }

    async def _write_angles(
        self, system: str, prompt: str, focuses: tuple[str, ...]
    ) -> list[Angle]:
        """Write angles for every focus at once. Fails only if every focus fails."""
        # The tag list sits in the system prompt so providers can cache it between searches.
        system += ", ".join(self.tags)
        replies = await asyncio.gather(
            *[self._ask(system, f"{prompt}\n\nFocus: {f}", _AnglesReply) for f in focuses],
            return_exceptions=True,
        )
        angles: list[Angle] = []
        for reply in replies:
            if isinstance(reply, ModelAPIError):
                logger.warning("Could not write some search angles: %s", reply)
            elif isinstance(reply, BaseException):
                raise reply
            else:
                angles += [
                    Angle(**a.model_dump())
                    for a in reply.angles[: self.settings.search_max_angles_per_focus]
                ]
        if not angles:
            raise ModelAPIError("The writing model returned no angles")
        return angles

    async def _ask[T: BaseModel](self, system: str, prompt: str, reply_type: type[T]) -> T:
        settings = self.settings
        # Only use hosts that honor the reply format.
        provider: dict[str, object] = {"require_parameters": True}
        if settings.writer_routing == "fastest":
            provider["sort"] = "throughput"
            provider["max_price"] = {
                "prompt": settings.writer_max_input_price,
                "completion": settings.writer_max_output_price,
            }
        start = time.monotonic()
        reply = await post_json(
            self.http,
            f"{OPENROUTER_URL}/chat/completions",
            headers={"Authorization": f"Bearer {settings.decision_api_key}"},
            payload={
                "model": settings.writer_model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "reply",
                        "strict": True,
                        "schema": reply_type.model_json_schema(),
                    },
                },
                "reasoning": {"enabled": False},
                "provider": provider,
            },
            timeout_seconds=settings.writer_timeout_seconds,
            max_retries=settings.model_max_retries,
            backoff_seconds=settings.model_retry_backoff_seconds,
            backup_after_seconds=settings.writer_backup_after_seconds,
        )
        try:
            body = reply.body
            self._count(body.get("usage") or {}, str(body.get("provider")), start, reply.copies)
            content = body["choices"][0]["message"]["content"]
            # Some hosts wrap the JSON in a Markdown code block anyway.
            content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip())
            return reply_type.model_validate(json.loads(content))
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
            detail = "invalid fields" if isinstance(exc, ValidationError) else repr(exc)
            raise ModelAPIError(f"Unreadable reply from the writing model: {detail}") from exc

    def _count(self, usage: dict[str, object], host: str, start: float, copies: int) -> None:
        def number(source: object, key: str) -> int:
            value = source.get(key) if isinstance(source, dict) else None
            return int(value) if isinstance(value, int | float) else 0

        prompt = number(usage, "prompt_tokens")
        output = number(usage, "completion_tokens")
        cached = number(usage.get("prompt_tokens_details"), "cached_tokens")
        cost = usage.get("cost")
        self.calls.append(WriterCall(host, time.monotonic() - start, prompt, cached, output))
        self._usage.input_tokens += prompt * copies
        self._usage.output_tokens += output * copies
        self._usage.cached_tokens += cached * copies
        self._usage.call_count += copies
        self._usage.cost_usd += copies * (
            float(cost)
            if isinstance(cost, int | float)
            else calculate_cost(self.settings.writer_model, prompt, output, cached)
        )
