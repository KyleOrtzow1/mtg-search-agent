"""Client for OpenRouter's /decisions endpoint.

Decision models answer typed questions about one shared input with probabilities
instead of text. fal serves the same endpoint, models and request shape, so
`decision_provider` in Settings switches between the two.
"""

from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import Settings
from app.pricing import calculate_cost
from app.search.model_api import ModelAPIError, post_json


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


class DecisionClient:
    def __init__(self, http_client: httpx.AsyncClient, settings: Settings, model: str = "") -> None:
        self._http = http_client
        self._settings = settings
        self.model = model or settings.decision_model

    async def ask(self, input_text: str, questions: list[Question]) -> DecisionResponse:
        """Ask every question about one input in a single request.

        Retries rate limits, server errors and network errors. Raises DecisionError
        when the request can't be completed or the response can't be read.
        """
        provider = _PROVIDERS[self._settings.decision_provider]
        payload = {
            "model": self.model,
            "state": input_text,
            "questions": {q.name: q.to_payload() for q in questions},
        }
        try:
            reply = await post_json(
                self._http,
                provider.url,
                headers={
                    "Authorization": f"{provider.auth_scheme} {self._settings.decision_api_key}"
                },
                payload=payload,
                timeout_seconds=self._settings.decision_timeout_seconds,
                max_retries=self._settings.model_max_retries,
                backoff_seconds=self._settings.model_retry_backoff_seconds,
                backup_after_seconds=self._settings.decision_backup_after_seconds,
            )
        except ModelAPIError as exc:
            raise DecisionError(f"Decision request failed: {exc}") from exc
        return self._parse(reply.body, questions, reply.copies)

    def _parse(
        self,
        body: Any,  # noqa: ANN401 - whatever JSON the provider sends
        questions: list[Question],
        copies: int,
    ) -> DecisionResponse:
        try:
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
            cost_usd = calculate_cost(self.model, input_tokens, 0, cached_tokens)

        return DecisionResponse(
            answers=answers,
            usage=DecisionUsage(
                input_tokens=input_tokens * copies,
                cached_tokens=cached_tokens * copies,
                cost_usd=cost_usd * copies,
                call_count=copies,
            ),
        )
