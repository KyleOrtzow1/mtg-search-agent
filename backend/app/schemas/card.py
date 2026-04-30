from pydantic import BaseModel, Field


class ImageUris(BaseModel):
    small: str | None = None
    normal: str | None = None
    large: str | None = None
    png: str | None = None
    art_crop: str | None = None
    border_crop: str | None = None


class CardFace(BaseModel):
    name: str
    mana_cost: str = ""
    type_line: str = ""
    oracle_text: str = ""
    image_uris: ImageUris | None = None


class Card(BaseModel):
    id: str
    name: str
    mana_cost: str = ""
    type_line: str
    oracle_text: str = ""
    colors: list[str]
    color_identity: list[str]
    cmc: float
    power: str | None = None
    toughness: str | None = None
    loyalty: str | None = None
    image_uris: ImageUris | None = None
    card_faces: list[CardFace] = Field(default_factory=list)


class CardResult(Card):
    power_score: int
    relevant: bool
    reasoning: str
