"""Integration tests for GET /api/preferences and PUT /api/preferences."""

from app.models import User
from httpx import AsyncClient


async def test_preferences_round_trip_all_five_fields(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
) -> None:
    user, token = authenticated_user
    headers = {"Authorization": f"Bearer {token}"}

    payload = {
        "colors": ["W", "U"],
        "format": "commander",
        "maxCmc": 4,
        "cardTypes": ["Creature", "Instant"],
        "colorFilterMode": "color",
    }

    put_resp = await client.put("/api/preferences", json=payload, headers=headers)
    assert put_resp.status_code == 200
    put_data = put_resp.json()
    assert put_data["colors"] == ["W", "U"]
    assert put_data["format"] == "commander"
    assert put_data["maxCmc"] == 4
    assert put_data["cardTypes"] == ["Creature", "Instant"]
    assert put_data["colorFilterMode"] == "color"

    get_resp = await client.get("/api/preferences", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json() == put_data


async def test_preferences_color_filter_mode_persists(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
) -> None:
    user, token = authenticated_user
    headers = {"Authorization": f"Bearer {token}"}

    await client.put(
        "/api/preferences",
        json={
            "colors": [],
            "format": None,
            "maxCmc": None,
            "cardTypes": [],
            "colorFilterMode": "color",
        },
        headers=headers,
    )

    resp = await client.get("/api/preferences", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["colorFilterMode"] == "color"


async def test_preferences_get_returns_defaults_when_none_saved(
    client: AsyncClient,
    authenticated_user: tuple[User, str],
) -> None:
    user, token = authenticated_user
    headers = {"Authorization": f"Bearer {token}"}

    resp = await client.get("/api/preferences", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["colors"] == []
    assert data["format"] is None
    assert data["maxCmc"] is None
    assert data["cardTypes"] == []
    assert data["colorFilterMode"] == "identity"
