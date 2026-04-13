"""
Shared test fixtures.

Fixture hierarchy:
  postgres_container (session) — starts a real Postgres container once per test run
  client (function)            — async HTTP client wired to the FastAPI app

When SQLAlchemy models are added, extend with:
  db_engine (session)     — async engine pointed at the test container
  db_session (function)   — SAVEPOINT-isolated AsyncSession; rolls back after each test

SAVEPOINT pattern (to be added):
    async with engine.connect() as conn:
        await conn.begin()
        await conn.begin_nested()          # SAVEPOINT
        session = AsyncSession(bind=conn)
        yield session
        await session.close()
        await conn.rollback()              # wipes every commit inside the test
"""

from collections.abc import AsyncGenerator, Iterator

import pytest
from app.main import app
from httpx import ASGITransport, AsyncClient
from testcontainers.postgres import PostgresContainer


@pytest.fixture(scope="session")
def postgres_container() -> Iterator[PostgresContainer]:
    """Start a Postgres 16 container once for the whole test session."""
    with PostgresContainer("postgres:16") as container:
        yield container


@pytest.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP client for testing FastAPI endpoints without a live server."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
