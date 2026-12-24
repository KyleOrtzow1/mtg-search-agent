"""Client for OpenRouter's /decisions endpoint.

Decision models answer typed questions about one shared input with probabilities
instead of text. fal serves the same endpoint, models and request shape, so
`decision_provider` in Settings switches between the two.
"""

import asyncio
import contextlib
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import Settings
from app.pricing import calculate_cost

logger = logging.getLogger(__name__)

_MAX_RETRY_DELAY_SECONDS = 30.0
_MAX_ERROR_CHARS = 300


@dataclass(frozen=True)
class _Provider:
    url: str
    auth_scheme: str


_PROVIDERS = {
    "openrouter": _Provider("https://openrouter.ai/api/v1/decisions", "Bearer"),
    "fal": _Provider("https://fal.run/openrouter/router/decisions", "Key"),
}


class DecisionError(Exception):
    """A decision request failed after all retries."""


@dataclass(frozen=True)
class Question:
    """One question. With no options it is yes/no; otherwise the model picks one option."""

    name: str
    instructions: str
    options: tuple[tuple[str, str], ...] = ()  # (value, description)

    def to_payload(self) -> dict[str, object]:
        if not self.options:
            return {"type": "noul", "instructions": self.instructions}
        return {
            "type": "choice",
            "instructions": self.instructions,
            "criteria": dict(self.options),
        }


@dataclass(frozen=True)
class DecisionUsage:
    input_tokens: int = 0
    cached_tokens: int = 0
    cost_usd: float = 0.0
    call_count: int = 0

    def __add__(self, other: "DecisionUsage") -> "DecisionUsage":
        return DecisionUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            cached_tokens=self.cached_tokens + other.cached_tokens,
            cost_usd=self.cost_usd + other.cost_usd,
            call_count=self.call_count + other.call_count,
        )


@dataclass(frozen=True)
class DecisionResponse:
    """Answers by question name. Refused and missing answers are left out.

    A yes/no answer is stored as {"yes": p}; a choice as {value: p} for every option.
    """

    answers: dict[str, dict[str, float]] = field(default_factory=dict)
    usage: DecisionUsage = field(default_factory=DecisionUsage)


def _parse_answer(question: Question, raw: dict[str, Any]) -> dict[str, float] | None:
    if raw.get("type") == "refusal":
        return None
    if not question.options:
        return {"yes": float(raw["noul"])}

    # Some models return only the winning option, without probabilities.
    probabilities = raw.get("probabilities") or {raw["choice"]: 1.0}
    return {value: float(probabilities.get(value, 0.0)) for value, _ in question.options}


def _retry_delay(response: httpx.Response | None, attempt: int, settings: Settings) -> float:
    delay = settings.evaluation_retry_backoff_seconds * (2 ** (attempt - 1))
    if response is not None:
        with contextlib.suppress(KeyError, ValueError):
            delay = max(0.0, float(response.headers["retry-after"]))
    return min(delay, _MAX_RETRY_DELAY_SECONDS)


class DecisionClient:
    def __init__(self, http_client: httpx.AsyncClient, settings: Settings) -> None:
        self._http = http_client
        self._settings = settings

    async def ask(self, input_text: str, questions: list[Question]) -> DecisionResponse:
        """Ask every question about one input in a single request.

        Retries rate limits, server errors and network errors. Raises DecisionError
        when the request can't be completed or the response can't be read.
        """
        provider = _PROVIDERS[self._settings.decision_provider]
        payload = {
            "model": self._settings.decision_model,
            "state": input_text,
            "questions": {q.name: q.to_payload() for q in questions},
        }
        max_attempts = self._settings.evaluation_max_retries + 1
        for attempt in range(1, max_attempts + 1):
            response: httpx.Response | None = None
            try:
                response = await self._http.post(
                    provider.url,
                    json=payload,
                    headers={
                        "Authorization": f"{provider.auth_scheme} {self._settings.decision_api_key}"
                    },
                    timeout=self._settings.decision_timeout_seconds,
                )
                error = f"HTTP {response.status_code}: {response.text[:_MAX_ERROR_CHARS]}"
            except httpx.TransportError as exc:
                error = f"{type(exc).__name__}: {exc}"

            if response is not None and response.is_success:
                return self._parse(response, questions)

            retryable = (
                response is None or response.status_code == 429 or response.status_code >= 500
            )
            if not retryable or attempt == max_attempts:
                raise DecisionError(f"Decision request failed: {error}")

            delay = _retry_delay(response, attempt, self._settings)
            logger.warning("Decision request failed (%s), retrying in %.2fs", error, delay)
            await asyncio.sleep(delay)

        raise AssertionError("unreachable")

    def _parse(self, response: httpx.Response, questions: list[Question]) -> DecisionResponse:
        try:
            body = response.json()
            raw_answers = body["answers"]
            answers: dict[str, dict[str, float]] = {}
            for question in questions:
                if question.name not in raw_answers:
                    continue
                parsed = _parse_answer(question, raw_answers[question.name])
                if parsed is not None:
                    answers[question.name] = parsed

            usage = body.get("usage") or {}
            input_tokens = int(usage.get("input_tokens") or 0)
            details = usage.get("input_tokens_details") or {}
            cached_tokens = int(details.get("cached_tokens") or 0)
            reported_cost = usage.get("cost")
            cost_usd = None if reported_cost is None else float(reported_cost)
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise DecisionError(f"Unreadable decision response: {exc!r}") from exc

        if cost_usd is None:
            cost_usd = calculate_cost(self._settings.decision_model, input_tokens, 0, cached_tokens)

        return DecisionResponse(
            answers=answers,
            usage=DecisionUsage(
                input_tokens=input_tokens,
                cached_tokens=cached_tokens,
                cost_usd=cost_usd,
                call_count=1,
            ),
        )
