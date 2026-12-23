from dataclasses import dataclass


@dataclass(frozen=True)
class ModelPricing:
    input_per_million_tokens: float  # USD, non-cached prompt tokens
    cached_per_million_tokens: float  # USD, cached prompt tokens (prompt caching discount)
    output_per_million_tokens: float  # USD, completion tokens


# Update rates: https://platform.openai.com/api/pricing
PRICING: dict[str, ModelPricing] = {
    "gpt-5.4": ModelPricing(
        input_per_million_tokens=2.50,
        cached_per_million_tokens=0.25,
        output_per_million_tokens=15.00,
    ),
    "gpt-5.4-nano": ModelPricing(
        input_per_million_tokens=0.20,
        cached_per_million_tokens=0.02,
        output_per_million_tokens=1.25,
    ),
    # Decision models: only input is billed. Rates read from Vercel AI Gateway's model
    # list on 2026-12-23. Where no cached rate is listed, cached input is full price.
    "typesafe-ai/jev": ModelPricing(0.042, 0.042, 0.0),
    "openai/gpt-6-luna-decisions": ModelPricing(0.10, 0.01, 0.0),
    # Direct at OpenAI. The output rate is for text calls; decisions report no output.
    "gpt-6-luna": ModelPricing(0.10, 0.01, 0.50),
    "google/gemini-decision-2": ModelPricing(0.10, 0.10, 0.0),
    "perplexity/pplx-decider-v1.3": ModelPricing(0.02, 0.02, 0.0),
}


def calculate_cost(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
) -> float:
    """Calculate USD cost for an OpenAI API call.

    Cached prompt tokens are billed at a reduced rate (prompt caching discount).
    Raises ValueError for unknown models — a search must not run if cost cannot be tracked.
    """
    if model not in PRICING:
        raise ValueError(
            f"Unknown model {model!r} in pricing table. "
            "Add it to backend/app/pricing.py before deploying."
        )
    rates = PRICING[model]
    non_cached = prompt_tokens - cached_tokens
    return (
        non_cached * rates.input_per_million_tokens
        + cached_tokens * rates.cached_per_million_tokens
        + completion_tokens * rates.output_per_million_tokens
    ) / 1_000_000
