"""Tests for evaluator._build_prompt."""

from app.schemas.card import Card, CardFace
from app.search.evaluator import _build_prompt


def _single_faced_card() -> Card:
    return Card(
        id="abc-1",
        name="Lightning Bolt",
        mana_cost="{R}",
        type_line="Instant",
        oracle_text="Lightning Bolt deals 3 damage to any target.",
        colors=["R"],
        color_identity=["R"],
        cmc=1.0,
    )


def _mdfc_card() -> Card:
    return Card(
        id="dfc-1",
        name="Spikefield Hazard // Spikefield Cave",
        mana_cost="",
        type_line="Instant // Land",
        oracle_text="",
        colors=["R"],
        color_identity=["R"],
        cmc=1.0,
        card_faces=[
            CardFace(
                name="Spikefield Hazard",
                mana_cost="{R}",
                type_line="Instant",
                oracle_text="Spikefield Hazard deals 1 damage to any target.",
            ),
            CardFace(
                name="Spikefield Cave",
                mana_cost="",
                type_line="Land",
                oracle_text="{T}: Add {R}.",
            ),
        ],
    )


def test_build_prompt_single_faced() -> None:
    prompt = _build_prompt([_single_faced_card()], "direct damage spells")

    assert "Mana Cost: {R}" in prompt
    assert "Text: Lightning Bolt deals 3 damage" in prompt
    assert "Face:" not in prompt


def test_build_prompt_mdfc_renders_both_faces() -> None:
    prompt = _build_prompt([_mdfc_card()], "modal dual-faced cards")

    assert "Face: Spikefield Hazard" in prompt
    assert "Cost: {R}" in prompt
    assert "Text: Spikefield Hazard deals 1 damage" in prompt
    assert "Face: Spikefield Cave" in prompt
    assert "Text: {T}: Add {R}." in prompt
    # top-level empty mana_cost/oracle_text should NOT appear as the card entry
    assert "Mana Cost: \n" not in prompt


def test_build_prompt_mdfc_skips_top_level_text() -> None:
    """MDFC branch must not render the blank top-level mana_cost/oracle_text."""
    prompt = _build_prompt([_mdfc_card()], "modal dual-faced cards")

    # The top-level type line "Instant // Land" is not rendered when card_faces is set
    assert "Type: Instant // Land" not in prompt


def test_build_prompt_mixed_cards() -> None:
    """A mix of single-faced and MDFC cards renders both correctly."""
    prompt = _build_prompt([_single_faced_card(), _mdfc_card()], "red cards")

    assert "Mana Cost: {R}" in prompt  # single-faced
    assert "Face: Spikefield Hazard" in prompt  # MDFC
