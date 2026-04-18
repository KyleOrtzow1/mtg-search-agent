import logging

from openai import AsyncOpenAI
from pydantic import BaseModel

from app.config import Settings
from app.schemas.card import Card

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
) -> list[CardEvaluation]:
    """Evaluate a batch of cards with one LLM call. Retries once on failure.

    Returns an empty list if both attempts fail (caller logs and skips).
    """
    if not cards:
        return []

    async def _attempt() -> list[CardEvaluation]:
        response = await client.beta.chat.completions.parse(
            model=settings.evaluation_model,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": _build_prompt(cards, user_query)},
            ],
            response_format=BatchEvaluationResult,
        )
        result = response.choices[0].message.parsed
        if result is None:
            raise ValueError("Parsed response was None")
        return result.evaluations

    try:
        return await _attempt()
    except Exception as exc:
        logger.warning(
            "evaluate_batch failed for %d cards, retrying: %s",
            len(cards),
            exc,
        )
        try:
            return await _attempt()
        except Exception as exc2:
            logger.warning(
                "evaluate_batch retry failed for %d cards, skipping: %s",
                len(cards),
                exc2,
            )
            return []
