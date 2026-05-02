"""Tests for evaluator._build_prompt."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from app.config import Settings
from app.schemas.card import Card, CardFace
from app.search.evaluator import (
    BatchEvaluationResult,
    CardEvaluation,
    _build_prompt,
    evaluate_batch,
)

_TEST_JWT_SECRET_SETTING = "jwt_" + "secret"
_TEST_JWT_SECRET_VALUE = "x" * 32


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {_TEST_JWT_SECRET_SETTING: _TEST_JWT_SECRET_VALUE}
    base.update(overrides)
    return Settings(**base)  # pyright: ignore[reportArgumentType]


class _RetryAfterError(Exception):
    def __init__(self, retry_after: str) -> None:
        super().__init__("rate limited")
        self.response = MagicMock(headers={"retry-after": retry_after})


def _single_faced_card() -> Card:
    return Card(
        id="abc-1",
        name="Lightning Bolt",
        mana_cost="{R}",
        type_line="Instant",
        oracle_text="Lightning Bolt deals 3 damage to any target.",
        colors=["R"],
        color_identity=["R"],
        cmc=1.0,
    )


def _mdfc_card() -> Card:
    return Card(
        id="dfc-1",
        name="Spikefield Hazard // Spikefield Cave",
        mana_cost="",
        type_line="Instant // Land",
        oracle_text="",
        colors=["R"],
        color_identity=["R"],
        cmc=1.0,
        card_faces=[
            CardFace(
                name="Spikefield Hazard",
                mana_cost="{R}",
                type_line="Instant",
                oracle_text="Spikefield Hazard deals 1 damage to any target.",
            ),
            CardFace(
                name="Spikefield Cave",
                mana_cost="",
                type_line="Land",
                oracle_text="{T}: Add {R}.",
            ),
        ],
    )


def test_build_prompt_single_faced() -> None:
    prompt = _build_prompt([_single_faced_card()], "direct damage spells")

    assert "Mana Cost: {R}" in prompt
    assert "Text: Lightning Bolt deals 3 damage" in prompt
    assert "Face:" not in prompt


def test_build_prompt_mdfc_renders_both_faces() -> None:
    prompt = _build_prompt([_mdfc_card()], "modal dual-faced cards")

    assert "Face: Spikefield Hazard" in prompt
    assert "Cost: {R}" in prompt
    assert "Text: Spikefield Hazard deals 1 damage" in prompt
    assert "Face: Spikefield Cave" in prompt
    assert "Text: {T}: Add {R}." in prompt
    # top-level empty mana_cost/oracle_text should NOT appear as the card entry
    assert "Mana Cost: \n" not in prompt


def test_build_prompt_mdfc_skips_top_level_text() -> None:
    """MDFC branch must not render the blank top-level mana_cost/oracle_text."""
    prompt = _build_prompt([_mdfc_card()], "modal dual-faced cards")

    # The top-level type line "Instant // Land" is not rendered when card_faces is set
    assert "Type: Instant // Land" not in prompt


def test_build_prompt_mixed_cards() -> None:
    """A mix of single-faced and MDFC cards renders both correctly."""
    prompt = _build_prompt([_single_faced_card(), _mdfc_card()], "red cards")

    assert "Mana Cost: {R}" in prompt  # single-faced
    assert "Face: Spikefield Hazard" in prompt  # MDFC


def _parsed_response(evals: list[CardEvaluation]) -> MagicMock:
    response = MagicMock()
    response.usage.prompt_tokens = 100
    response.usage.completion_tokens = 40
    response.usage.prompt_tokens_details.cached_tokens = 10
    response.choices = [
        MagicMock(message=MagicMock(parsed=BatchEvaluationResult(evaluations=evals)))
    ]
    return response


@pytest.mark.asyncio
async def test_evaluate_batch_retries_with_configured_backoff() -> None:
    settings = _settings(evaluation_max_retries=1, evaluation_retry_backoff_seconds=0.25)
    evals = [
        CardEvaluation(
            card_id="abc-1",
            card_name="Lightning Bolt",
            relevant=True,
            power_score=8,
            reasoning="test",
        )
    ]
    parse_mock = AsyncMock(side_effect=[RuntimeError("temporary"), _parsed_response(evals)])
    client = MagicMock()
    client.beta.chat.completions.parse = parse_mock
    sleep_mock = AsyncMock()

    with patch("app.search.evaluator.asyncio.sleep", sleep_mock):
        result, usage = await evaluate_batch([_single_faced_card()], "burn", client, settings)

    sleep_mock.assert_awaited_once_with(0.25)
    assert parse_mock.await_count == 2
    assert result == evals
    assert usage.call_count == 1


@pytest.mark.asyncio
async def test_evaluate_batch_uses_retry_after_header() -> None:
    settings = _settings(evaluation_max_retries=1, evaluation_retry_backoff_seconds=0.25)
    evals = [
        CardEvaluation(
            card_id="abc-1",
            card_name="Lightning Bolt",
            relevant=True,
            power_score=8,
            reasoning="test",
        )
    ]
    parse_mock = AsyncMock(side_effect=[_RetryAfterError("2.5"), _parsed_response(evals)])
    client = MagicMock()
    client.beta.chat.completions.parse = parse_mock
    sleep_mock = AsyncMock()

    with patch("app.search.evaluator.asyncio.sleep", sleep_mock):
        result, _usage = await evaluate_batch([_single_faced_card()], "burn", client, settings)

    sleep_mock.assert_awaited_once_with(2.5)
    assert parse_mock.await_count == 2
    assert result == evals
