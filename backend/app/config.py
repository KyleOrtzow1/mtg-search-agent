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
    auth_cookie_secure: bool = True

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
    query_generator_max_tool_rounds: int = Field(default=3, ge=1)
    query_generator_max_retries: int = Field(default=1, ge=0)
    query_generator_retry_backoff_seconds: float = Field(default=1.0, ge=0)
    query_generator_timeout_seconds: float = Field(default=30.0, gt=0)
    evaluation_batch_size: int = 10
    evaluation_max_concurrency: int = 100
    max_evaluated_cards_per_loop: int = 2000
    evaluation_max_retries: int = 1
    evaluation_retry_backoff_seconds: float = 1.0
    max_results_per_search: int = 10000
    search_query_max_length: int = Field(default=500, ge=1)

    @field_validator(
        "max_search_loops",
        "evaluation_batch_size",
        "evaluation_max_concurrency",
        "max_evaluated_cards_per_loop",
        "max_results_per_search",
        "evaluation_max_retries",
    )
    @classmethod
    def _reject_negative_limits(cls, v: int) -> int:
        if v < 0:
            raise ValueError("limit settings must be non-negative")
        return v

    @field_validator(
        "evaluation_batch_size",
        "evaluation_max_concurrency",
        "max_evaluated_cards_per_loop",
    )
    @classmethod
    def _reject_zero_evaluation_limits(cls, v: int) -> int:
        if v == 0:
            raise ValueError("evaluation limit settings must be greater than zero")
        return v

    @field_validator("evaluation_retry_backoff_seconds")
    @classmethod
    def _reject_negative_backoff(cls, v: float) -> float:
        if v < 0:
            raise ValueError("EVALUATION_RETRY_BACKOFF_SECONDS must be non-negative")
        return v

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
