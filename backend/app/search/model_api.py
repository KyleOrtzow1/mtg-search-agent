"""POST to a model provider's JSON API, retrying the failures that can pass."""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)

OPENROUTER_URL = "https://openrouter.ai/api/v1"

_MAX_RETRY_DELAY_SECONDS = 30.0
_MAX_ERROR_CHARS = 300


class ModelAPIError(Exception):
    """A model request failed after all retries, or its reply can't be read."""


@dataclass(frozen=True)
class ModelReply:
    body: Any
    # How many copies of the request the provider answered or was still working on. Copies that
    # lost to a faster one are billed too, but their reply never arrives to say what they cost.
    copies: int = 1


def _retry_delay(response: httpx.Response | None, attempt: int, backoff_seconds: float) -> float:
    delay = backoff_seconds * (2 ** (attempt - 1))
    if response is not None:
        with contextlib.suppress(KeyError, ValueError):
            delay = max(0.0, float(response.headers["retry-after"]))
    return min(delay, _MAX_RETRY_DELAY_SECONDS)


async def _send_with_backup(
    send: Callable[[], Awaitable[httpx.Response]], backup_after_seconds: float
) -> tuple[httpx.Response, int]:
    """Send again if the reply is slow, and return the first good one.

    A few requests land on a host that stalls, and the whole search would wait for them. The
    slower copy is dropped. Also returns how many copies are billed.
    """
    tasks = [asyncio.ensure_future(send())]
    try:
        await asyncio.wait(tasks, timeout=backup_after_seconds)
        if not tasks[0].done():
            tasks.append(asyncio.ensure_future(send()))
        waiting = set(tasks)
        while waiting:
            done, waiting = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                if task.exception() is None and task.result().is_success:
                    return task.result(), 1 + len(waiting)
        return await tasks[0], 1
    finally:
        for task in tasks:
            task.cancel()


async def post_json(
    http: httpx.AsyncClient,
    url: str,
    *,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_seconds: float,
    max_retries: int,
    backoff_seconds: float,
    backup_after_seconds: float | None = None,
) -> ModelReply:
    """Return the decoded reply. Retries rate limits, server errors and network errors."""

    async def _send() -> httpx.Response:
        return await http.post(url, json=payload, headers=headers, timeout=timeout_seconds)

    max_attempts = max_retries + 1
    for attempt in range(1, max_attempts + 1):
        response: httpx.Response | None = None
        copies = 1
        try:
            if backup_after_seconds is None:
                response = await _send()
            else:
                response, copies = await _send_with_backup(_send, backup_after_seconds)
            error = f"HTTP {response.status_code}: {response.text[:_MAX_ERROR_CHARS]}"
        except httpx.TransportError as exc:
            error = f"{type(exc).__name__}: {exc}"

        if response is not None and response.is_success:
            try:
                return ModelReply(response.json(), copies)
            except ValueError as exc:
                raise ModelAPIError(f"Reply is not JSON: {exc}") from exc

        retryable = response is None or response.status_code == 429 or response.status_code >= 500
        if not retryable or attempt == max_attempts:
            raise ModelAPIError(error)

        delay = _retry_delay(response, attempt, backoff_seconds)
        logger.warning("Model request failed (%s), retrying in %.2fs", error, delay)
        await asyncio.sleep(delay)

    raise AssertionError("unreachable")
