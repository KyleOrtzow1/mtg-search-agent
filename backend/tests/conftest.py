"""
Shared test fixtures.

Fixture hierarchy:
  postgres_container (session) — starts a real Postgres container once per test run
  db_engine          (session) — async engine pointed at the test container; schema created once
  db_session         (function) — SAVEPOINT-isolated AsyncSession; rolled back after each test
  client             (function) — async HTTP client wired to the FastAPI app with get_db overridden

SAVEPOINT pattern: each test runs inside an outer transaction that is always rolled back.
`join_transaction_mode="create_savepoint"` makes application `session.commit()` calls release
a savepoint (not the outer transaction), and a new savepoint is opened automatically.
"""

# ruff: noqa: E402 -- JWT_SECRET must be set before `app.*` imports trigger Settings()
import os

os.environ.setdefault("JWT_SECRET", "test-jwt-secret-thirty-two-bytes!!")
os.environ["OPEN_SIGNUP"] = "true"  # Tests of the invite list turn this off

from collections.abc import AsyncGenerator, Callable, Iterator
from typing import Any
from uuid import uuid4

import pytest
import pytest_asyncio
from app.auth.google import GoogleUserInfo, _reset_jwks_cache
from app.auth.jwt import create_access_token
from app.config import get_settings
from app.db import Base
from app.dependencies import get_db, get_google_user_info_dep
from app.main import app
from app.models.user import User
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession, create_async_engine
from testcontainers.postgres import PostgresContainer


@pytest.fixture(scope="session")
def postgres_container() -> Iterator[PostgresContainer]:
    """Start a Postgres 16 container once for the whole test session."""
    with PostgresContainer("postgres:16") as container:
        yield container


def _async_url(container: PostgresContainer) -> str:
    url = container.get_connection_url()
    # testcontainers returns postgresql+psycopg2://... — swap in asyncpg
    if "+psycopg2" in url:
        return url.replace("+psycopg2", "+asyncpg")
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


@pytest_asyncio.fixture(scope="session")
async def db_engine(
    postgres_container: PostgresContainer,
) -> AsyncGenerator[AsyncEngine, None]:
    engine = create_async_engine(_async_url(postgres_container))
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    conn: AsyncConnection
    async with db_engine.connect() as conn:
        await conn.begin()
        session = AsyncSession(
            bind=conn,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
        try:
            yield session
        finally:
            await session.close()
            await conn.rollback()


@pytest_asyncio.fixture
async def client(
    db_session: AsyncSession,
) -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP client with get_db overridden to the test's SAVEPOINT session."""

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest_asyncio.fixture
async def authenticated_user(db_session: AsyncSession) -> tuple[User, str]:
    """Insert a User row and return (user, access_token)."""
    user = User(
        google_sub=f"sub-{uuid4()}",
        email=f"test-{uuid4()}@example.com",
        name="Test User",
    )
    db_session.add(user)
    await db_session.flush()
    await db_session.refresh(user)

    settings = get_settings()
    token = create_access_token(user.id, settings)
    return user, token


@pytest.fixture
def override_google_user_info() -> Iterator[Callable[[GoogleUserInfo], None]]:
    """
    Test helper: call the yielded setter with a GoogleUserInfo to make the
    google_callback endpoint return it without hitting Google.
    """
    _reset_jwks_cache()

    def _set(info: GoogleUserInfo) -> None:
        async def _fetcher(code: str, redirect_uri: str, settings: Any) -> GoogleUserInfo:
            return info

        def _provider() -> Any:
            return _fetcher

        app.dependency_overrides[get_google_user_info_dep] = _provider

    try:
        yield _set
    finally:
        app.dependency_overrides.pop(get_google_user_info_dep, None)
        _reset_jwks_cache()
