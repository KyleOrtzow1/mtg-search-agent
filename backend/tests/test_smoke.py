from httpx import AsyncClient
from testcontainers.postgres import PostgresContainer


async def test_healthz(client: AsyncClient) -> None:
    response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_postgres_fixture_starts(postgres_container: PostgresContainer) -> None:
    """Verify the testcontainers Postgres fixture starts successfully."""
    url = postgres_container.get_connection_url()
    assert url is not None
    assert "postgres" in url
