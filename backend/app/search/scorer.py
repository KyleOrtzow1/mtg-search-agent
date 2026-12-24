"""Score cards against a search with a decision model, then order the best ones.

Fit decides which cards belong: a card does the job, helps you do it, or neither.
Quality decides the order among cards that fit: costs less mana for the same effect,
gives something extra, works more reliably. Card prices in money play no part.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import combinations

from app.config import Settings
from app.schemas.card import Card
from app.search.decision_client import (
    DecisionClient,
    DecisionError,
    DecisionResponse,
    DecisionUsage,
    Question,
)

logger = logging.getLogger(__name__)


class Fit(StrEnum):
    does = "does"
    helps = "helps"
    neither = "neither"


_FIT_OPTIONS = (
    (Fit.does.value, "The card itself does what the search asks for."),
    (
        Fit.helps.value,
        "The card doesn't do it itself, but clearly helps, "
        "for example by finding, enabling or repeating it.",
    ),
    (Fit.neither.value, "The card neither does it nor clearly helps."),
)

# Said once per request, because the questions repeat for every card or pair and cost far more.
_QUALITY_GUIDE = (
    "Rate how good each card is for this search, compared with every other Magic card that could "
    "do the job. Ignore what cards cost in money."
)
_COMPARE_GUIDE = (
    "Compare the cards in pairs. The better card for this search does the job for less mana, "
    "gives something extra, or works more reliably. Ignore what cards cost in money."
)

_QUALITY_OPTIONS = (
    ("best", "Among the very best cards for this: cheap to cast for what it does, or does extra."),
    ("strong", "A strong choice for this, with only small drawbacks."),
    ("fair", "Works, but costs more mana, does less or is less reliable than better options."),
    ("poor", "A weak or clunky way to do this. Players would rarely choose it."),
)
_QUALITY_VALUES = {"best": 1.0, "strong": 0.67, "fair": 0.33, "poor": 0.0}

# Stands in for a comparison that failed, so neither card gains from it.
_NO_PREFERENCE = {"first": 0.0, "second": 0.0, "same": 1.0}


@dataclass(frozen=True)
class CardScore:
    card: Card
    does: float
    helps: float
    neither: float
    # Probability of "yes" for each check. None when the model declined to answer.
    checks: dict[str, float | None] = field(default_factory=dict)

    @property
    def fit(self) -> Fit:
        """Whether the card belongs at all, then whether it does the job or only helps."""
        if self.neither >= self.does + self.helps:
            return Fit.neither
        return Fit.does if self.does >= self.helps else Fit.helps

    @property
    def fit_score(self) -> float:
        """0 to 1. Helping counts for half as much as doing."""
        return self.does + 0.5 * self.helps

    @property
    def certainty(self) -> float:
        """0 to 1. How sure the model was that the card does the job, or at least helps."""
        return self.does if self.fit is Fit.does else self.does + self.helps


@dataclass(frozen=True)
class ScoringResult:
    scores: list[CardScore]
    unscored: list[Card]  # Cards the model could not judge, so callers never lose them silently.
    usage: DecisionUsage


@dataclass(frozen=True)
class RankingResult:
    ranked: list[CardScore]
    comparison_complete: bool  # False when some comparisons failed and counted as ties.
    usage: DecisionUsage


def describe_card(card: Card) -> str:
    """Rules text only. Leaves out IDs and prices, which don't affect fit."""
    if card.card_faces:
        lines = [card.name]
        lines += [
            f"Face: {f.name} | {f.mana_cost or 'no mana cost'} | {f.type_line} | {f.oracle_text}"
            for f in card.card_faces
        ]
    else:
        lines = [
            f"{card.name} | {card.mana_cost or 'no mana cost'} | {card.type_line}",
            card.oracle_text,
        ]
    if card.power is not None and card.toughness is not None:
        lines.append(f"Power/toughness: {card.power}/{card.toughness}")
    if card.loyalty is not None:
        lines.append(f"Loyalty: {card.loyalty}")
    return "\n".join(line for line in lines if line)


def build_input(user_query: str, cards: list[Card], guide: str = "") -> str:
    parts = [
        "Magic: The Gathering cards found for a player's search.",
        f'Search: "{user_query}"',
    ]
    if guide:
        parts.append(guide)
    parts += [f"[Card {i}]\n{describe_card(card)}" for i, card in enumerate(cards, start=1)]
    return "\n\n".join(parts)


def _fit_question(number: int, card: Card) -> Question:
    return Question(
        name=f"c{number}_fit",
        instructions=f"How well does Card {number} ({card.name}) fit the search?",
        options=_FIT_OPTIONS,
    )


def _check_question(number: int, card: Card, index: int, check: str) -> Question:
    return Question(
        name=f"c{number}_check{index}",
        instructions=f"About Card {number} ({card.name}): {check}",
    )


def build_scoring_questions(cards: list[Card], checks: list[str]) -> list[Question]:
    questions: list[Question] = []
    for number, card in enumerate(cards, start=1):
        questions.append(_fit_question(number, card))
        questions += [_check_question(number, card, i, c) for i, c in enumerate(checks)]
    return questions


def _read_scores(
    cards: list[Card], checks: list[str], response: DecisionResponse
) -> tuple[list[CardScore], list[Card]]:
    scores: list[CardScore] = []
    unscored: list[Card] = []
    for number, card in enumerate(cards, start=1):
        fit = response.answers.get(f"c{number}_fit")
        if fit is None:
            unscored.append(card)
            continue
        check_answers = {
            check: response.answers.get(f"c{number}_check{i}", {}).get("yes")
            for i, check in enumerate(checks)
        }
        scores.append(
            CardScore(
                card=card,
                does=fit[Fit.does],
                helps=fit[Fit.helps],
                neither=fit[Fit.neither],
                checks=check_answers,
            )
        )
    return scores, unscored


async def score_cards(
    user_query: str,
    cards: list[Card],
    checks: list[str],
    client: DecisionClient,
    settings: Settings,
) -> ScoringResult:
    """Judge every card's fit, several cards per request and several requests at once."""
    questions_per_card = 1 + len(checks)
    batch_size = min(
        settings.decision_cards_per_call,
        settings.decision_max_questions_per_call // questions_per_card,
    )
    if batch_size < 1:
        raise ValueError("Too many checks to fit one card in a decision request")

    semaphore = asyncio.Semaphore(settings.decision_max_concurrency)

    async def _score_batch(batch: list[Card]) -> ScoringResult:
        async with semaphore:
            try:
                response = await client.ask(
                    build_input(user_query, batch), build_scoring_questions(batch, checks)
                )
            except DecisionError as exc:
                logger.warning("Could not score %d cards: %s", len(batch), exc)
                return ScoringResult([], batch, DecisionUsage())
        scores, unscored = _read_scores(batch, checks, response)
        return ScoringResult(scores, unscored, response.usage)

    batches = [cards[i : i + batch_size] for i in range(0, len(cards), batch_size)]
    results = await asyncio.gather(*[_score_batch(b) for b in batches])
    return ScoringResult(
        scores=[s for r in results for s in r.scores],
        unscored=[c for r in results for c in r.unscored],
        usage=sum((r.usage for r in results), DecisionUsage()),
    )


async def rate_quality(
    user_query: str, scores: list[CardScore], client: DecisionClient
) -> tuple[list[float], DecisionUsage]:
    """Rate how good each card is at the job, 0 to 1, in one request.

    This gives a rough order cheaply. `rank_finalists` settles the order at the top. A card the
    model won't rate gets a middling value.
    """
    questions = [
        Question(
            name=f"c{number}_quality",
            instructions=f"How good is Card {number} ({score.card.name}) for this search?",
            options=_QUALITY_OPTIONS,
        )
        for number, score in enumerate(scores, start=1)
    ]
    response = await client.ask(
        build_input(user_query, [s.card for s in scores], _QUALITY_GUIDE), questions
    )
    qualities: list[float] = []
    for question in questions:
        answer = response.answers.get(question.name)
        qualities.append(
            0.5
            if answer is None
            else sum(_QUALITY_VALUES[level] * p for level, p in answer.items())
        )
    return qualities, response.usage


def _fit_group(score: CardScore, does_before_helps: bool) -> int:
    """Cards in a lower group always rank first. Edit here to change the ranking rule."""
    if not does_before_helps:
        return 0
    return 0 if score.fit is Fit.does else 1


def order_by_fit(scores: list[CardScore], does_before_helps: bool) -> list[CardScore]:
    """Drop cards that don't fit and order the rest by fit alone."""
    return sorted(
        (s for s in scores if s.fit is not Fit.neither),
        key=lambda s: (_fit_group(s, does_before_helps), -s.fit_score, s.card.name),
    )


def _compare_question(name: str, first: tuple[int, Card], second: tuple[int, Card]) -> Question:
    return Question(
        name=name,
        instructions="Which card is better?",
        options=(
            ("first", f"Card {first[0]} ({first[1].name})"),
            ("second", f"Card {second[0]} ({second[1].name})"),
            ("same", "About equal"),
        ),
    )


async def rank_finalists(
    user_query: str,
    scores: list[CardScore],
    client: DecisionClient,
    settings: Settings,
) -> RankingResult:
    """Order the best-fitting cards by comparing each pair that could swap places.

    With `ranking_does_before_helps` on, a card that does the job always ranks above
    one that only helps, so only cards in the same group are compared.
    """
    grouped = settings.ranking_does_before_helps
    finalists = order_by_fit(scores, grouped)[: settings.ranking_finalists]
    groups = [_fit_group(s, grouped) for s in finalists]
    pairs = [
        # Swap every other pair so a model that favors the first card can't favor one card.
        (a, b) if (a + b) % 2 else (b, a)
        for a, b in combinations(range(len(finalists)), 2)
        if groups[a] == groups[b]
    ]

    limit = settings.decision_max_questions_per_call
    chunks = [pairs[i : i + limit] for i in range(0, len(pairs), limit)]
    input_text = build_input(user_query, [s.card for s in finalists], _COMPARE_GUIDE)
    semaphore = asyncio.Semaphore(settings.decision_max_concurrency)

    async def _compare(chunk: list[tuple[int, int]]) -> DecisionResponse | None:
        questions = [
            _compare_question(f"p{a}_{b}", (a + 1, finalists[a].card), (b + 1, finalists[b].card))
            for a, b in chunk
        ]
        async with semaphore:
            try:
                return await client.ask(input_text, questions)
            except DecisionError as exc:
                logger.warning("Could not compare %d pairs: %s", len(chunk), exc)
                return None

    responses = [r for r in await asyncio.gather(*[_compare(c) for c in chunks]) if r is not None]
    answers = {name: answer for r in responses for name, answer in r.answers.items()}

    points: list[list[float]] = [[] for _ in finalists]
    for a, b in pairs:
        answer = answers.get(f"p{a}_{b}")
        if answer is None:
            answer = _NO_PREFERENCE
        points[a].append(answer["first"] + 0.5 * answer["same"])
        points[b].append(answer["second"] + 0.5 * answer["same"])

    complete = len(answers) == len(pairs)
    # Being cheap or strong can't lift a card to the top if it may not even do the job.
    quality = [
        s.certainty * (sum(p) / len(p) if p else 0.0)
        for s, p in zip(finalists, points, strict=True)
    ]
    order = sorted(
        range(len(finalists)),
        key=lambda i: (groups[i], -quality[i], -finalists[i].fit_score, finalists[i].card.name),
    )
    return RankingResult(
        ranked=[finalists[i] for i in order],
        comparison_complete=complete,
        usage=sum((r.usage for r in responses), DecisionUsage()),
    )
