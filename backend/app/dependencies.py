from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends
from openai import AsyncOpenAI

from app.config import Settings, get_settings


def get_openai_client(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AsyncOpenAI:
    """
    Return a shared OpenAI async client.
    Override in tests via app.dependency_overrides[get_openai_client].
    """
    return AsyncOpenAI(api_key=settings.openai_api_key)


async def get_db() -> AsyncGenerator[None, None]:
    """
    Database session dependency. Stub until SQLAlchemy models are added.

    Will be replaced with a SAVEPOINT-isolated AsyncSession once models exist:
        async with async_session_factory() as session:
            await session.begin_nested()  # SAVEPOINT
            yield session

    Override in tests via app.dependency_overrides[get_db].
    """
    yield None
