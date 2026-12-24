"""Slow and failing model requests."""

import asyncio

import httpx
import pytest
from app.search.model_api import ModelAPIError, post_json


async def _post(replies: list[tuple[float, int]]) -> tuple[object, int]:
    """Send one request. Each copy waits, then answers with a status. Returns reply and copies."""
    sent = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal sent
        sent += 1
        number = sent
        delay, status = replies[number - 1]
        await asyncio.sleep(delay)
        return httpx.Response(status, json={"copy": number})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        body = await post_json(
            http,
            "https://example.test",
            headers={},
            payload={},
            timeout_seconds=5,
            max_retries=0,
            backoff_seconds=0,
            backup_after_seconds=0.02,
        )
    return body, sent


async def test_a_quick_reply_needs_no_backup() -> None:
    assert await _post([(0, 200)]) == ({"copy": 1}, 1)


async def test_a_stalled_request_is_replaced_by_its_backup() -> None:
    assert await asyncio.wait_for(_post([(30, 200), (0, 200)]), 2) == ({"copy": 2}, 2)


async def test_a_failed_backup_leaves_the_first_request_running() -> None:
    assert await _post([(0.1, 200), (0, 500)]) == ({"copy": 1}, 2)


async def test_both_copies_failing_is_an_error() -> None:
    with pytest.raises(ModelAPIError, match="HTTP 500"):
        await _post([(0.05, 500), (0, 503)])
