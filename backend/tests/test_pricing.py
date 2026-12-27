import pytest
from app.pricing import PRICING, ModelPricing, calculate_cost

_MODEL = "deepseek/deepseek-v4.1-flash-1214"


def test_known_model_input_cost() -> None:
    model = _MODEL
    cost = calculate_cost(model, prompt_tokens=1_000_000, completion_tokens=0)
    assert cost == pytest.approx(PRICING[model].input_per_million_tokens)


def test_known_model_output_cost() -> None:
    model = _MODEL
    cost = calculate_cost(model, prompt_tokens=0, completion_tokens=1_000_000)
    assert cost == pytest.approx(PRICING[model].output_per_million_tokens)


def test_known_model_combined_cost() -> None:
    model = _MODEL
    rates = PRICING[model]
    cost = calculate_cost(model, prompt_tokens=2_000_000, completion_tokens=500_000)
    expected = 2 * rates.input_per_million_tokens + 0.5 * rates.output_per_million_tokens
    assert cost == pytest.approx(expected)


def test_cached_tokens_billed_at_their_own_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(PRICING, "cheap-cache", ModelPricing(2.0, 0.5, 10.0))
    cost = calculate_cost(
        "cheap-cache", prompt_tokens=1_000_000, completion_tokens=0, cached_tokens=500_000
    )
    assert cost == pytest.approx(0.5 * 2.0 + 0.5 * 0.5)


def test_zero_tokens_returns_zero() -> None:
    assert calculate_cost(_MODEL, prompt_tokens=0, completion_tokens=0) == 0.0


def test_unknown_model_raises() -> None:
    with pytest.raises(ValueError, match="Unknown model"):
        calculate_cost("gpt-99-fake", prompt_tokens=100, completion_tokens=50)


def test_all_configured_models_have_entries() -> None:
    from app.config import get_settings

    settings = get_settings()
    assert settings.writer_model in PRICING
    assert settings.decision_model in PRICING
