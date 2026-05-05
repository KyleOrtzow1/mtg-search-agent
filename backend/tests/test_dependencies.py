from types import SimpleNamespace
from typing import cast

from app.dependencies import get_openai_client
from openai import AsyncOpenAI
from starlette.requests import HTTPConnection


def test_get_openai_client_returns_app_state_client() -> None:
    openai_client = cast(AsyncOpenAI, SimpleNamespace())
    connection = HTTPConnection(
        {"type": "http", "app": SimpleNamespace(state=SimpleNamespace(openai=openai_client))}
    )

    assert get_openai_client(connection) is openai_client
