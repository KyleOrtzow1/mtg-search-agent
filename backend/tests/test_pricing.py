import pytest
from app.pricing import PRICING, calculate_cost


def test_known_model_input_cost() -> None:
    model = "gpt-5.4"
    cost = calculate_cost(model, prompt_tokens=1_000_000, completion_tokens=0)
    assert cost == pytest.approx(PRICING[model].input_per_million_tokens)


def test_known_model_output_cost() -> None:
    model = "gpt-5.4"
    cost = calculate_cost(model, prompt_tokens=0, completion_tokens=1_000_000)
    assert cost == pytest.approx(PRICING[model].output_per_million_tokens)


def test_known_model_combined_cost() -> None:
    model = "gpt-5.4-nano"
    rates = PRICING[model]
    cost = calculate_cost(model, prompt_tokens=2_000_000, completion_tokens=500_000)
    expected = 2 * rates.input_per_million_tokens + 0.5 * rates.output_per_million_tokens
    assert cost == pytest.approx(expected)


def test_cached_tokens_billed_at_reduced_rate() -> None:
    model = "gpt-5.4"
    rates = PRICING[model]
    # 1M prompt tokens, all cached
    full_cost = calculate_cost(model, prompt_tokens=1_000_000, completion_tokens=0, cached_tokens=0)
    cached_cost = calculate_cost(
        model, prompt_tokens=1_000_000, completion_tokens=0, cached_tokens=1_000_000
    )
    assert cached_cost == pytest.approx(rates.cached_per_million_tokens)
    assert cached_cost < full_cost


def test_partial_cache_hit() -> None:
    model = "gpt-5.4"
    rates = PRICING[model]
    cost = calculate_cost(
        model, prompt_tokens=1_000_000, completion_tokens=0, cached_tokens=500_000
    )
    expected = 0.5 * rates.input_per_million_tokens + 0.5 * rates.cached_per_million_tokens
    assert cost == pytest.approx(expected)


def test_zero_tokens_returns_zero() -> None:
    assert calculate_cost("gpt-5.4", prompt_tokens=0, completion_tokens=0) == 0.0


def test_unknown_model_raises() -> None:
    with pytest.raises(ValueError, match="Unknown model"):
        calculate_cost("gpt-99-fake", prompt_tokens=100, completion_tokens=50)


def test_all_configured_models_have_entries() -> None:
    from app.config import get_settings

    settings = get_settings()
    assert settings.query_generator_model in PRICING
    assert settings.evaluation_model in PRICING
