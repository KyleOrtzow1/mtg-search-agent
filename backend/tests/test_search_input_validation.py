import pytest
from app.config import Settings
from app.schemas.filters import CardType, Color, FilterState
from app.schemas.websocket import StartSearchMessage
from pydantic import ValidationError


def _valid_jwt_value() -> str:
    return "x" * 32


def test_start_search_query_is_trimmed() -> None:
    msg = StartSearchMessage(query="  draw cards  ", filters=FilterState())

    assert msg.query == "draw cards"


@pytest.mark.parametrize("query", ["", "   "])
def test_start_search_rejects_blank_query(query: str) -> None:
    with pytest.raises(ValidationError):
        StartSearchMessage(query=query, filters=FilterState())


def test_filter_state_rejects_negative_max_cmc() -> None:
    with pytest.raises(ValidationError):
        FilterState(max_cmc=-1)


def test_filter_state_rejects_too_many_colors() -> None:
    with pytest.raises(ValidationError):
        FilterState(colors=[Color.W, Color.U, Color.B, Color.R, Color.G, Color.C, Color.W])


def test_filter_state_rejects_too_many_card_types() -> None:
    with pytest.raises(ValidationError):
        FilterState(
            card_types=[
                CardType.creature,
                CardType.instant,
                CardType.sorcery,
                CardType.enchantment,
                CardType.artifact,
                CardType.planeswalker,
                CardType.land,
                CardType.creature,
            ]
        )


def test_filter_state_normalizes_duplicate_filter_values() -> None:
    filters = FilterState(
        colors=[Color.W, Color.W, Color.U],
        card_types=[CardType.creature, CardType.creature, CardType.instant],
    )

    assert filters.colors == [Color.W, Color.U]
    assert filters.card_types == [CardType.creature, CardType.instant]


def test_search_query_max_length_is_tunable() -> None:
    settings = Settings(
        jwt_secret=_valid_jwt_value(),
        search_query_max_length=42,
    )

    assert settings.search_query_max_length == 42


def test_search_query_max_length_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        Settings(
            jwt_secret=_valid_jwt_value(),
            search_query_max_length=0,
        )
