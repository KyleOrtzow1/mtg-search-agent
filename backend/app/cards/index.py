"""Rank every card in the game against a search, in memory and without any model calls.

Each angle is searched three ways: by Scryfall's Tagger tags, by the words in the rules
text (BM25), and by meaning (embeddings). The rankings are then merged by position, so
their very different scores never have to be compared directly.
"""

import math
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from app.cards.files import CardRecord, TagRecord
from app.schemas.card import Card
from app.schemas.filters import Color, FilterState

type Vector = NDArray[np.float32]
type Mask = NDArray[np.bool_]
type Scores = NDArray[np.float32]

_TOKEN = re.compile(r"\{[^}]+\}|~|[+-]?\d+/[+-]?\d+|[a-z0-9]+(?:['-][a-z0-9]+)*")
_COLOR_BITS = {"W": 1, "U": 2, "B": 4, "R": 8, "G": 16}
_BM25_K1 = 1.2
_BM25_B = 0.6
_RANK_OFFSET = 60  # Standard constant for reciprocal rank fusion
_PRIOR_CARDS = 5  # How many average cards a pattern must outweigh before it counts
_MIN_TRAIT_RATIO = 1.1
_VECTOR_RIDGE = 10.0  # Higher trusts single judged cards less and what they share more
_LIST_LENGTH = 1500  # How far down each ranking still counts


@dataclass(frozen=True)
class Angle:
    """One way to look for cards. Every part is optional except the name."""

    name: str
    meaning: str = ""
    wordings: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    cards: list[str] = field(default_factory=list)  # Card names worth judging directly
    types: list[str] = field(default_factory=list)  # The type line has at least one of these
    max_mana_value: float | None = None
    min_power: float | None = None
    min_toughness: float | None = None


def tokenize(text: str) -> list[str]:
    """Split into words and mana symbols, dropping plural endings."""
    tokens = _TOKEN.findall(text.lower())
    return [t[:-1] if len(t) > 3 and t[-1] == "s" and t[-2] != "s" else t for t in tokens]


def _terms(text: str) -> list[str]:
    """Words plus neighboring pairs, so word order counts for something."""
    words = tokenize(text)
    return words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]


def rules_text(card: Card) -> str:
    """All faces' rules text, with the card's own name replaced by ~."""
    parts = [card.oracle_text, *(f.oracle_text for f in card.card_faces)]
    text = "\n".join(p for p in parts if p)
    for name in {card.name, *(f.name for f in card.card_faces)}:
        text = text.replace(name, "~")
    return text


def embedding_text(card: Card) -> str:
    costs = card.mana_cost or " // ".join(f.mana_cost for f in card.card_faces if f.mana_cost)
    return f"{card.name} | {costs} | {card.type_line}\n{rules_text(card)}"


def _color_bits(colors: Sequence[str]) -> int:
    return sum(_COLOR_BITS.get(c, 0) for c in set(colors))


def _number(value: str | None) -> float:
    try:
        return float(value) if value is not None else math.nan
    except ValueError:
        return math.nan  # "*" and similar


class _WordIndex:
    """BM25 over single words and word pairs."""

    def __init__(self, documents: list[str]) -> None:
        self._size = len(documents)
        postings: dict[str, tuple[list[int], list[int]]] = defaultdict(lambda: ([], []))
        lengths = np.zeros(self._size, dtype=np.float32)
        for doc, text in enumerate(documents):
            counts: dict[str, int] = defaultdict(int)
            for term in _terms(text):
                counts[term] += 1
            lengths[doc] = sum(counts.values())
            for term, count in counts.items():
                docs, amounts = postings[term]
                docs.append(doc)
                amounts.append(count)

        average = float(lengths.mean()) if self._size else 1.0
        length_factor = _BM25_K1 * (1 - _BM25_B + _BM25_B * lengths / max(average, 1.0))
        self.members = {term: docs for term, (docs, _) in postings.items()}
        self._postings: dict[str, tuple[NDArray[np.int32], Scores]] = {}
        for term, (docs, amounts) in postings.items():
            ids = np.array(docs, dtype=np.int32)
            tf = np.array(amounts, dtype=np.float32)
            idf = math.log(1 + (self._size - len(docs) + 0.5) / (len(docs) + 0.5))
            weights = idf * tf * (_BM25_K1 + 1) / (tf + length_factor[ids])
            self._postings[term] = (ids, weights.astype(np.float32))

    def score(self, text: str) -> Scores:
        scores = np.zeros(self._size, dtype=np.float32)
        for term in set(_terms(text)):
            if term in self._postings:
                ids, weights = self._postings[term]
                scores[ids] += weights
        return scores


class _Traits:
    """Which words, word pairs and tags each card has, for learning from judged cards."""

    def __init__(self, members: Sequence[Sequence[int] | NDArray[np.int32]], size: int) -> None:
        shared = [m for m in members if len(m) > 1]  # A trait of one card can't lead to another
        counts = np.array([len(m) for m in shared], np.int64)
        self._cards = np.concatenate(
            [np.asarray(m, np.int32) for m in shared] or [np.zeros(0, np.int32)]
        )
        self._ids = np.repeat(np.arange(len(shared), dtype=np.int32), counts)
        self._rates = counts / max(size, 1)
        self._per_card = np.bincount(self._cards, minlength=size)
        self._size = size

    def score(self, weights: Scores) -> Scores:
        """Score every card by the traits that good cards have more often than other cards."""
        if not len(self._rates):
            return np.zeros(self._size, np.float32)
        found = np.bincount(self._ids, weights=weights[self._cards], minlength=len(self._rates))
        rate = (found + _PRIOR_CARDS * self._rates) / (weights.sum() + _PRIOR_CARDS)
        ratio = rate / self._rates
        # Traits barely more common among good cards are noise.
        lift = np.where(ratio > _MIN_TRAIT_RATIO, np.log(ratio), 0) * rate
        totals = np.bincount(self._cards, weights=lift[self._ids], minlength=self._size)
        return (totals / np.sqrt(self._per_card + 1)).astype(np.float32)


class CardIndex:
    def __init__(
        self, records: list[CardRecord], tags: list[TagRecord], vectors: Vector | None
    ) -> None:
        """`vectors` holds one unit-length row per card, or None to skip meaning search."""
        if vectors is not None and len(vectors) != len(records):
            raise ValueError("Each card needs exactly one vector")
        self.cards = [r.card for r in records]
        self.vectors = vectors
        self._words = _WordIndex(
            [
                f"{c.name}\n{c.type_line}\n{rules_text(c)}\n{' '.join(r.keywords)}"
                for r, c in ((r, r.card) for r in records)
            ]
        )

        by_oracle_id = {r.oracle_id: i for i, r in enumerate(records)}
        self._tags: dict[str, NDArray[np.int32]] = {}
        self.tag_descriptions: dict[str, str] = {}
        for tag in tags:
            members = [by_oracle_id[o] for o in tag.oracle_ids if o in by_oracle_id]
            if members:
                self._tags[tag.slug] = np.array(members, dtype=np.int32)
                self.tag_descriptions[tag.slug] = tag.description

        self._traits = _Traits([*self._words.members.values(), *self._tags.values()], len(records))
        del self._words.members

        self._by_name: dict[str, int] = {}
        for i, card in enumerate(self.cards):
            for face in card.card_faces:
                self._by_name.setdefault(face.name.lower(), i)
        # Full names win over the name of another card's face.
        self._by_name |= {card.name.lower(): i for i, card in enumerate(self.cards)}

        self._identity = np.array([_color_bits(c.color_identity) for c in self.cards], np.uint8)
        self._colors = np.array([_color_bits(c.colors) for c in self.cards], np.uint8)
        self._mana_value = np.array([c.cmc for c in self.cards], np.float32)
        self._power = np.array([_number(c.power) for c in self.cards], np.float32)
        self._toughness = np.array([_number(c.toughness) for c in self.cards], np.float32)
        self._type_lines = [c.type_line.lower() for c in self.cards]
        self._legal = {
            name: np.array([name in r.legal_formats for r in records], np.bool_)
            for name in {f for r in records for f in r.legal_formats}
        }

    def __len__(self) -> int:
        return len(self.cards)

    def find(self, name: str) -> int | None:
        return self._by_name.get(name.strip().lower())

    def tag_sizes(self) -> dict[str, int]:
        return {slug: len(members) for slug, members in self._tags.items()}

    def _has_type(self, types: Sequence[str]) -> Mask:
        wanted = [t.lower() for t in types]
        return np.array([any(t in line for t in wanted) for line in self._type_lines], np.bool_)

    def filter_mask(self, filters: FilterState) -> Mask:
        """Cards the visitor's filters allow. A card must have every chosen card type."""
        mask = np.ones(len(self), np.bool_)
        if filters.colors:
            allowed = _color_bits([c.value for c in filters.colors if c is not Color.C])
            bits = self._identity if filters.color_filter_mode == "identity" else self._colors
            mask &= (bits & ~np.uint8(allowed)) == 0
        if filters.format:
            mask &= self._legal.get(filters.format.value, np.zeros(len(self), np.bool_))
        if filters.max_cmc is not None:
            mask &= self._mana_value <= filters.max_cmc
        for card_type in filters.card_types:
            mask &= self._has_type([card_type.value])
        return mask

    def _angle_mask(self, angle: Angle) -> Mask:
        mask = np.ones(len(self), np.bool_)
        if angle.types:
            mask &= self._has_type(angle.types)
        if angle.max_mana_value is not None:
            mask &= self._mana_value <= angle.max_mana_value
        # Comparisons with NaN are False, so cards without a number drop out.
        if angle.min_power is not None:
            mask &= self._power >= angle.min_power
        if angle.min_toughness is not None:
            mask &= self._toughness >= angle.min_toughness
        return mask

    def _tag_scores(self, slugs: Sequence[str]) -> Scores:
        """Rare tags say more about a card than common ones, so they count for more."""
        scores = np.zeros(len(self), np.float32)
        for slug in set(slugs):
            members = self._tags.get(slug)
            if members is not None:
                scores[members] += math.log(1 + len(self) / len(members))
        return scores

    @staticmethod
    def _add_ranking(merged: Scores, scores: Scores, allowed: Mask) -> None:
        candidates = np.flatnonzero(allowed & (scores > 0))
        if len(candidates) > _LIST_LENGTH:
            best = np.argpartition(-scores[candidates], _LIST_LENGTH)[:_LIST_LENGTH]
            candidates = candidates[best]
        order = candidates[np.argsort(-scores[candidates], kind="stable")]
        # Equal scores share the best position, so ties never depend on file order.
        values = scores[order]
        positions = np.searchsorted(-values, -values, side="left")
        merged[order] += 1 / (_RANK_OFFSET + 1 + positions.astype(np.float32))

    def rank_angle(self, angle: Angle, vector: Vector | None, allowed: Mask) -> Scores:
        """Score every allowed card for one angle. Zero means no match at all."""
        merged = np.zeros(len(self), np.float32)
        mask = allowed & self._angle_mask(angle)
        if angle.tags:
            self._add_ranking(merged, self._tag_scores(angle.tags), mask)
        for wording in angle.wordings:
            self._add_ranking(merged, self._words.score(wording), mask)
        if vector is not None:
            merged += self.rank_similar(vector, mask)
        for name in angle.cards:
            card = self.find(name)
            if card is not None and allowed[card]:
                merged[card] += 1  # Outranks anything that was only matched
        if not merged.any() and angle.types:
            merged[mask] = 1 / (_RANK_OFFSET + _LIST_LENGTH)
        return merged

    def rank_similar(self, vector: Vector, allowed: Mask) -> Scores:
        merged = np.zeros(len(self), np.float32)
        if self.vectors is not None:
            self._add_ranking(merged, self.vectors @ vector, allowed)
        return merged

    def rank_learned(self, judged: dict[int, float], allowed: Mask) -> Scores:
        """Rank every card by its likeness to the judged cards that fit.

        `judged` maps a card's position to how well it did, from 0 (doesn't fit) to 1.
        """
        merged = np.zeros(len(self), np.float32)
        positions = np.fromiter(judged, np.int64, len(judged))
        values = np.fromiter(judged.values(), np.float32, len(judged))
        if not (values > 0).any():
            return merged
        weights = np.zeros(len(self), np.float32)
        weights[positions] = values
        self._add_ranking(merged, self._traits.score(weights), allowed)
        if self.vectors is not None:
            # Ridge regression on the judged cards, so misses push lookalikes down.
            known = self.vectors[positions]
            kernel = known @ known.T + _VECTOR_RIDGE * np.eye(len(known), dtype=np.float32)
            direction = (known.T @ np.linalg.solve(kernel, values)).astype(np.float32)
            self._add_ranking(merged, self.vectors @ direction, allowed)
        return merged


def pick_cards(rankings: list[Scores], limit: int) -> list[int]:
    """Choose the most promising cards from several rankings.

    Half come from the combined ranking. The rest are taken from each ranking in turn, so
    an unusual angle still gets its own best cards judged.
    """
    if not rankings:
        return []
    combined = np.sum(rankings, axis=0)
    chosen: dict[int, None] = {}

    def best_first(scores: Scores) -> list[int]:
        found = np.flatnonzero(scores > 0)
        return [int(i) for i in found[np.argsort(-scores[found], kind="stable")][:limit]]

    everything = best_first(combined)
    chosen.update(dict.fromkeys(everything[: math.ceil(limit / 2)]))
    lists = [iter(best_first(r)) for r in rankings]
    while lists and len(chosen) < limit:
        remaining = []
        for ranking in lists:
            card = next((c for c in ranking if c not in chosen), None)
            if card is None:
                continue
            remaining.append(ranking)
            if len(chosen) < limit:
                chosen[card] = None
        lists = remaining
    return list(chosen)
