import logging

from openai import AsyncOpenAI
from pydantic import BaseModel

from app.config import Settings
from app.pricing import calculate_cost
from app.schemas.card import Card
from app.schemas.usage import StageUsage

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are evaluating Magic: The Gathering cards for relevance to a user's search query.

For each card evaluate:
- relevant: Does this card match what the user is looking for? (true/false)
- power_score: How good is the card. How powerful is the card (1–10)
- reasoning: Brief explanation (1–2 sentences)

Return evaluations for every card provided.\
"""


class CardEvaluation(BaseModel):
    card_id: str
    card_name: str
    relevant: bool
    power_score: int
    reasoning: str


class BatchEvaluationResult(BaseModel):
    evaluations: list[CardEvaluation]


def _build_prompt(cards: list[Card], user_query: str) -> str:
    lines = [f'User is searching for: "{user_query}"', "", "Evaluate these cards:"]
    for card in cards:
        if card.card_faces:
            face_text = ""
            for face in card.card_faces:
                face_text += (
                    f"\n  Face: {face.name} | Type: {face.type_line}"
                    f" | Cost: {face.mana_cost} | Text: {face.oracle_text}"
                )
            entry = f"\n---\nID: {card.id}\nName: {card.name}{face_text}"
        else:
            entry = (
                f"\n---\nID: {card.id}\nName: {card.name}\nType: {card.type_line}"
                f"\nMana Cost: {card.mana_cost}\nText: {card.oracle_text}"
            )
        if card.power is not None and card.toughness is not None:
            entry += f"\nP/T: {card.power}/{card.toughness}"
        if card.loyalty is not None:
            entry += f"\nLoyalty: {card.loyalty}"
        lines.append(entry)
    return "\n".join(lines)


async def evaluate_batch(
    cards: list[Card],
    user_query: str,
    client: AsyncOpenAI,
    settings: Settings,
) -> tuple[list[CardEvaluation], StageUsage]:
    """Evaluate a batch of cards with one LLM call. Retries once on failure.

    Returns an empty list paired with whatever usage was recorded if both attempts fail.
    """
    model = settings.evaluation_model
    prompt_tokens = 0
    completion_tokens = 0
    cached_tokens = 0
    call_count = 0

    if not cards:
        return [], StageUsage(
            stage_name="evaluation",
            model=model,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            cost_usd=0.0,
            call_count=0,
        )

    def _accumulate_usage(response: object) -> None:
        nonlocal prompt_tokens, completion_tokens, cached_tokens, call_count
        usage = getattr(response, "usage", None)
        if usage:
            prompt_tokens += usage.prompt_tokens
            completion_tokens += usage.completion_tokens
            details = getattr(usage, "prompt_tokens_details", None)
            cached_tokens += getattr(details, "cached_tokens", 0) or 0
        call_count += 1

    async def _attempt() -> list[CardEvaluation]:
        response = await client.beta.chat.completions.parse(
            model=model,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": _build_prompt(cards, user_query)},
            ],
            response_format=BatchEvaluationResult,
        )
        _accumulate_usage(response)
        result = response.choices[0].message.parsed
        if result is None:
            raise ValueError("Parsed response was None")
        return result.evaluations

    def _build_stage_usage() -> StageUsage:
        return StageUsage(
            stage_name="evaluation",
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            cached_tokens=cached_tokens,
            cost_usd=calculate_cost(model, prompt_tokens, completion_tokens, cached_tokens),
            call_count=call_count,
        )

    try:
        evals = await _attempt()
        return evals, _build_stage_usage()
    except Exception as exc:
        logger.warning(
            "evaluate_batch failed for %d cards, retrying: %s",
            len(cards),
            exc,
        )
        try:
            evals = await _attempt()
            return evals, _build_stage_usage()
        except Exception as exc2:
            logger.warning(
                "evaluate_batch retry failed for %d cards, skipping: %s",
                len(cards),
                exc2,
            )
            return [], _build_stage_usage()
