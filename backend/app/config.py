from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Database
    database_url: str = "postgresql+asyncpg://mtg_search:changeme@localhost:5432/mtg_search"
    db_pool_size: int = 20
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800

    # CORS
    cors_allow_origins: list[str] = ["http://localhost:3000"]

    # OpenAI
    openai_api_key: str = ""

    # Google OAuth
    google_client_id: str = ""
    google_client_secret: str = ""

    # Closed-beta email whitelist (comma-separated in env, empty = block all)
    beta_whitelist_emails: str = ""

    # JWT
    jwt_secret: str
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7

    @field_validator("jwt_secret")
    @classmethod
    def _reject_insecure_jwt_secret(cls, v: str) -> str:
        if not v:
            raise ValueError("JWT_SECRET must be set")
        if v == "dev-secret-change-in-production":
            raise ValueError("JWT_SECRET must not be the committed sentinel default")
        if len(v) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return v

    # LLM Models
    query_generator_model: str = "gpt-5.4"
    evaluation_model: str = "gpt-5.4-nano"

    # Search Loop
    max_search_loops: int = 5
    evaluation_batch_size: int = 10
    max_results_per_search: int = 10000
    search_query_max_length: int = Field(default=500, ge=1)

    # Scryfall
    scryfall_rate_limit_ms: int = 100
    scryfall_max_pages: int = 10

    # Results
    top_cards_to_display: int = 10

    # Tag Search
    tag_fuzzy_threshold: int = 60
    tag_max_results: int = 10


@lru_cache
def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]
