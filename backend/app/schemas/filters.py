from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict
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

    colors: list[Color] = []
    format: Format | None = None
    max_cmc: int | None = None
    card_types: list[CardType] = []
    color_filter_mode: Literal["identity", "color"] = "identity"
