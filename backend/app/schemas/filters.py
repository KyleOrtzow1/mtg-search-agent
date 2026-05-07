from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel


class Color(StrEnum):
    W = "W"
    U = "U"
    B = "B"
    R = "R"
    G = "G"
    C = "C"


class Format(StrEnum):
    commander = "commander"
    standard = "standard"
    modern = "modern"
    pioneer = "pioneer"
    legacy = "legacy"
    vintage = "vintage"
    pauper = "pauper"


class CardType(StrEnum):
    creature = "Creature"
    instant = "Instant"
    sorcery = "Sorcery"
    enchantment = "Enchantment"
    artifact = "Artifact"
    planeswalker = "Planeswalker"
    land = "Land"


class FilterState(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    colors: list[Color] = Field(default_factory=list, max_length=len(Color))
    format: Format | None = None
    max_cmc: int | None = Field(default=None, ge=0)
    card_types: list[CardType] = Field(default_factory=list, max_length=len(CardType))
    color_filter_mode: Literal["identity", "color"] = "identity"

    @field_validator("colors")
    @classmethod
    def _dedupe_colors(cls, colors: list[Color]) -> list[Color]:
        return list(dict.fromkeys(colors))

    @field_validator("card_types")
    @classmethod
    def _dedupe_card_types(cls, card_types: list[CardType]) -> list[CardType]:
        return list(dict.fromkeys(card_types))
