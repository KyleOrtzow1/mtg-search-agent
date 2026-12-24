"""Slow and failing model requests."""

import asyncio

import httpx
import pytest
from app.config import Settings
from app.search.decision_client import DecisionClient
from app.search.model_api import ModelAPIError, post_json


async def _post(replies: list[tuple[float, int]]) -> tuple[object, int]:
    """Send one request. Returns the reply and how many copies are billed."""
    sent = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal sent
        sent += 1
        number = sent
        delay, status = replies[number - 1]
        await asyncio.sleep(delay)
        return httpx.Response(status, json={"copy": number})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        reply = await post_json(
            http,
            "https://example.test",
            headers={},
            payload={},
            timeout_seconds=5,
            max_retries=0,
            backoff_seconds=0,
            backup_after_seconds=0.02,
        )
    return reply.body, reply.copies


async def test_a_quick_reply_needs_no_backup() -> None:
    assert await _post([(0, 200)]) == ({"copy": 1}, 1)


async def test_a_stalled_request_is_replaced_by_its_backup() -> None:
    assert await asyncio.wait_for(_post([(30, 200), (0, 200)]), 2) == ({"copy": 2}, 2)


async def test_a_failed_backup_leaves_the_first_request_running() -> None:
    assert await _post([(0.1, 200), (0, 500)]) == ({"copy": 1}, 1)


async def test_both_copies_failing_is_an_error() -> None:
    with pytest.raises(ModelAPIError, match="HTTP 500"):
        await _post([(0.05, 500), (0, 503)])


async def test_a_dropped_copy_still_counts_towards_the_cost() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal sent
        sent += 1
        await asyncio.sleep(30 if sent == 1 else 0)
        usage = {"input_tokens": 100, "cost": 0.01}
        return httpx.Response(200, json={"answers": {}, "usage": usage})

    sent = 0
    settings = Settings(  # pyright: ignore[reportCallIssue]
        jwt_secret="x" * 32, decision_backup_after_seconds=0.02
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        usage = (await DecisionClient(http, settings).ask("cards", [])).usage
    assert (usage.call_count, usage.input_tokens, usage.cost_usd) == (2, 200, pytest.approx(0.02))
