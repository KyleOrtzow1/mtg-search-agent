"""Regression tests for query_generator.generate_query."""

from dataclasses import dataclass
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest
from app.config import Settings
from app.schemas.filters import FilterState
from app.search.query_generator import GeneratedQuery, generate_query
from openai import AsyncOpenAI


def _make_settings(**overrides: object) -> Settings:
    base = {
        "jwt_secret": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "query_generator_model": "gpt-5.4",
        "query_generator_retry_backoff_seconds": 0.0,
        "tag_fuzzy_threshold": 60,
        "tag_max_results": 10,
    }
    base.update(overrides)
    return Settings(**base)  # pyright: ignore[reportArgumentType]


def _create_response(message: object, finish_reason: str) -> SimpleNamespace:
    return SimpleNamespace(
        usage=None,
        choices=[SimpleNamespace(message=message, finish_reason=finish_reason)],
    )


def _parse_response(parsed: GeneratedQuery | None) -> SimpleNamespace:
    return SimpleNamespace(
        usage=None,
        choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))],
    )


@dataclass
class _ClientHarness:
    client: AsyncOpenAI
    create: AsyncMock
    parse: AsyncMock


def _make_client(
    *,
    create_side_effect: list[object],
    parse_return_value: object | None = None,
    parse_side_effect: list[object] | None = None,
) -> _ClientHarness:
    create = AsyncMock(side_effect=create_side_effect)
    if parse_side_effect is not None:
        parse = AsyncMock(side_effect=parse_side_effect)
    else:
        parse = AsyncMock(return_value=parse_return_value)
    client = cast(
        AsyncOpenAI,
        SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create)),
            beta=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse))),
        ),
    )
    return _ClientHarness(client=client, create=create, parse=parse)


@pytest.mark.asyncio
async def test_generate_query_excludes_final_create_message_before_parse_no_tool_path() -> None:
    settings = _make_settings()
    final_message = SimpleNamespace(content='{"query":"otag:draw"}', tool_calls=None)
    expected = GeneratedQuery(query="otag:draw", explanation="Uses draw tags")
    harness = _make_client(
        create_side_effect=[_create_response(final_message, "stop")],
        parse_return_value=_parse_response(expected),
    )

    result, usage = await generate_query(
        user_query="draw spells",
        filters=FilterState(),
        previous_queries=[],
        stats=None,
        hints=[],
        tags=["draw", "ramp"],
        client=harness.client,
        settings=settings,
    )

    assert result == expected
    assert usage.call_count == 2

    harness.parse.assert_awaited_once()
    assert harness.parse.await_args is not None
    parse_messages = harness.parse.await_args.kwargs["messages"]
    assert len(parse_messages) == 2
    assert [message["role"] for message in parse_messages] == ["system", "user"]
    assert final_message not in parse_messages


@pytest.mark.asyncio
async def test_generate_query_caps_tool_call_rounds_before_parse() -> None:
    settings = _make_settings(query_generator_max_tool_rounds=2)
    first_tool_call = SimpleNamespace(id="call-1")
    second_tool_call = SimpleNamespace(id="call-2")
    first_tool_message = SimpleNamespace(content=None, tool_calls=[first_tool_call])
    second_tool_message = SimpleNamespace(content=None, tool_calls=[second_tool_call])
    expected = GeneratedQuery(query="otag:draw", explanation="Uses draw tags")
    harness = _make_client(
        create_side_effect=[
            _create_response(first_tool_message, "tool_calls"),
            _create_response(second_tool_message, "tool_calls"),
        ],
        parse_return_value=_parse_response(expected),
    )

    dispatch_tag_search = AsyncMock(
        side_effect=[("call-1", '["draw"]'), ("call-2", '["card-draw"]')]
    )

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr("app.search.query_generator._dispatch_tag_search", dispatch_tag_search)

        result, usage = await generate_query(
            user_query="draw spells",
            filters=FilterState(),
            previous_queries=[],
            stats=None,
            hints=[],
            tags=["draw", "ramp"],
            client=harness.client,
            settings=settings,
        )

    assert result == expected
    assert usage.call_count == 3
    assert harness.create.await_count == 2
    dispatch_tag_search.assert_awaited()
    assert dispatch_tag_search.await_count == 2

    harness.parse.assert_awaited_once()
    assert harness.parse.await_args is not None
    parse_messages = harness.parse.await_args.kwargs["messages"]
    assert len(parse_messages) == 6
    assert parse_messages[2] is first_tool_message
    assert parse_messages[3] == {
        "role": "tool",
        "tool_call_id": "call-1",
        "content": '["draw"]',
    }
    assert parse_messages[4] is second_tool_message
    assert parse_messages[5] == {
        "role": "tool",
        "tool_call_id": "call-2",
        "content": '["card-draw"]',
    }


@pytest.mark.asyncio
async def test_generate_query_retries_transient_create_failure() -> None:
    settings = _make_settings(query_generator_max_retries=1)
    final_message = SimpleNamespace(content='{"query":"otag:draw"}', tool_calls=None)
    expected = GeneratedQuery(query="otag:draw", explanation="Uses draw tags")
    harness = _make_client(
        create_side_effect=[RuntimeError("transient"), _create_response(final_message, "stop")],
        parse_return_value=_parse_response(expected),
    )

    result, usage = await generate_query(
        user_query="draw spells",
        filters=FilterState(),
        previous_queries=[],
        stats=None,
        hints=[],
        tags=["draw", "ramp"],
        client=harness.client,
        settings=settings,
    )

    assert result == expected
    assert usage.call_count == 3
    assert harness.create.await_count == 2
    harness.parse.assert_awaited_once()


@pytest.mark.asyncio
async def test_generate_query_retries_transient_parse_failure() -> None:
    settings = _make_settings(query_generator_max_retries=1)
    final_message = SimpleNamespace(content='{"query":"otag:draw"}', tool_calls=None)
    expected = GeneratedQuery(query="otag:draw", explanation="Uses draw tags")
    harness = _make_client(
        create_side_effect=[_create_response(final_message, "stop")],
        parse_side_effect=[RuntimeError("transient"), _parse_response(expected)],
    )

    result, usage = await generate_query(
        user_query="draw spells",
        filters=FilterState(),
        previous_queries=[],
        stats=None,
        hints=[],
        tags=["draw", "ramp"],
        client=harness.client,
        settings=settings,
    )

    assert result == expected
    assert usage.call_count == 3
    harness.create.assert_awaited_once()
    assert harness.parse.await_count == 2


@pytest.mark.asyncio
async def test_generate_query_falls_back_when_parse_returns_empty_response() -> None:
    settings = _make_settings(query_generator_max_retries=0)
    final_message = SimpleNamespace(content='{"query":"otag:draw"}', tool_calls=None)
    harness = _make_client(
        create_side_effect=[_create_response(final_message, "stop")],
        parse_return_value=_parse_response(None),
    )

    result, usage = await generate_query(
        user_query="draw cards",
        filters=FilterState(),
        previous_queries=[],
        stats=None,
        hints=[],
        tags=["draw", "ramp"],
        client=harness.client,
        settings=settings,
    )

    assert result.query == "(name:draw OR o:draw) (name:cards OR o:cards)"
    assert "conservative keyword fallback" in result.explanation
    assert usage.call_count == 2
    harness.create.assert_awaited_once()
    harness.parse.assert_awaited_once()


@pytest.mark.asyncio
async def test_generate_query_excludes_final_create_message_before_parse_after_tool_calls() -> None:
    settings = _make_settings()
    tool_call = SimpleNamespace(id="call-1")
    tool_message = SimpleNamespace(content=None, tool_calls=[tool_call])
    final_message = SimpleNamespace(content='{"query":"otag:draw"}', tool_calls=None)
    expected = GeneratedQuery(query="otag:draw", explanation="Uses draw tags")
    harness = _make_client(
        create_side_effect=[
            _create_response(tool_message, "tool_calls"),
            _create_response(final_message, "stop"),
        ],
        parse_return_value=_parse_response(expected),
    )

    dispatch_tag_search = AsyncMock(return_value=("call-1", '["draw"]'))

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr("app.search.query_generator._dispatch_tag_search", dispatch_tag_search)

        result, usage = await generate_query(
            user_query="draw spells",
            filters=FilterState(),
            previous_queries=[],
            stats=None,
            hints=[],
            tags=["draw", "ramp"],
            client=harness.client,
            settings=settings,
        )

    assert result == expected
    assert usage.call_count == 3
    dispatch_tag_search.assert_awaited_once()
    assert dispatch_tag_search.await_args is not None
    assert dispatch_tag_search.await_args.args == (tool_call, ["draw", "ramp"], settings)

    harness.parse.assert_awaited_once()
    assert harness.parse.await_args is not None
    parse_messages = harness.parse.await_args.kwargs["messages"]
    assert len(parse_messages) == 4
    assert [parse_messages[0]["role"], parse_messages[1]["role"]] == ["system", "user"]
    assert parse_messages[2] is tool_message
    assert parse_messages[3] == {
        "role": "tool",
        "tool_call_id": "call-1",
        "content": '["draw"]',
    }
    assert final_message not in parse_messages
