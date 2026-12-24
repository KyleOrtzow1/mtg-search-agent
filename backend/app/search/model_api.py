"""POST to a model provider's JSON API, retrying the failures that can pass."""

import asyncio
import contextlib
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

OPENROUTER_URL = "https://openrouter.ai/api/v1"

_MAX_RETRY_DELAY_SECONDS = 30.0
_MAX_ERROR_CHARS = 300


class ModelAPIError(Exception):
    """A model request failed after all retries, or its reply can't be read."""


def _retry_delay(response: httpx.Response | None, attempt: int, backoff_seconds: float) -> float:
    delay = backoff_seconds * (2 ** (attempt - 1))
    if response is not None:
        with contextlib.suppress(KeyError, ValueError):
            delay = max(0.0, float(response.headers["retry-after"]))
    return min(delay, _MAX_RETRY_DELAY_SECONDS)


async def post_json(
    http: httpx.AsyncClient,
    url: str,
    *,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_seconds: float,
    max_retries: int,
    backoff_seconds: float,
) -> Any:  # noqa: ANN401 - whatever JSON the provider sends
    """Return the decoded reply. Retries rate limits, server errors and network errors."""
    max_attempts = max_retries + 1
    for attempt in range(1, max_attempts + 1):
        response: httpx.Response | None = None
        try:
            response = await http.post(url, json=payload, headers=headers, timeout=timeout_seconds)
            error = f"HTTP {response.status_code}: {response.text[:_MAX_ERROR_CHARS]}"
        except httpx.TransportError as exc:
            error = f"{type(exc).__name__}: {exc}"

        if response is not None and response.is_success:
            try:
                return response.json()
            except ValueError as exc:
                raise ModelAPIError(f"Reply is not JSON: {exc}") from exc

        retryable = response is None or response.status_code == 429 or response.status_code >= 500
        if not retryable or attempt == max_attempts:
            raise ModelAPIError(error)

        delay = _retry_delay(response, attempt, backoff_seconds)
        logger.warning("Model request failed (%s), retrying in %.2fs", error, delay)
        await asyncio.sleep(delay)

    raise AssertionError("unreachable")
