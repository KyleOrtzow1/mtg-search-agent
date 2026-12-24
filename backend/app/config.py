from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Environment
    app_env: Literal["development", "staging", "production"] = "development"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    # Database
    # Pool sizing is tuned for a single-replica Azure Container Apps deployment
    # backed by an Azure Database for PostgreSQL Burstable B1ms / B2s tier
    # (~50–100 max_connections). With workers=1 this leaves headroom for
    # Alembic, observability, and other connections.
    database_url: str = "postgresql+asyncpg://mtg_search:changeme@localhost:5432/mtg_search"
    db_pool_size: int = 10
    db_max_overflow: int = 5
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800

    # CORS
    cors_allow_origins: list[str] = ["http://localhost:3000"]

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, v: object) -> list[str]:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        if isinstance(v, list):
            return v
        raise ValueError("CORS_ALLOW_ORIGINS must be a comma-separated string or list")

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

    # Decision model (card scoring). Not used by live searches yet; see evals/README.md.
    # fal serves OpenRouter's decision models too, so model names work with either.
    decision_provider: Literal["openrouter", "fal"] = "openrouter"
    decision_api_key: str = ""
    decision_model: str = "typesafe/jev-1.16"
    decision_timeout_seconds: float = Field(default=20.0, gt=0)
    decision_cards_per_call: int = Field(default=20, ge=1)
    decision_max_questions_per_call: int = Field(default=400, ge=1)
    decision_max_concurrency: int = Field(default=20, ge=1)

    # Ranking
    ranking_finalists: int = Field(default=40, ge=1)
    # True: every card that does the job ranks above every card that only helps.
    # False: a great helper can beat a weak card that does it.
    ranking_does_before_helps: bool = True

    # Search Loop
    max_search_loops: int = 5
    query_generator_max_tool_rounds: int = Field(default=3, ge=1)
    query_generator_max_retries: int = Field(default=1, ge=0)
    query_generator_retry_backoff_seconds: float = Field(default=1.0, ge=0)
    query_generator_timeout_seconds: float = Field(default=30.0, gt=0)
    evaluation_batch_size: int = 10
    # Tuned for the single-vCPU Burstable Azure host. 30 keeps OpenAI tail
    # latency manageable under one CPU; raise once we move off the burstable
    # tier and have headroom.
    evaluation_max_concurrency: int = 30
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

    @model_validator(mode="after")
    def _enforce_production_requirements(self) -> "Settings":
        if not self.is_production:
            return self
        errors: list[str] = []
        if not self.openai_api_key:
            errors.append("OPENAI_API_KEY must be set in production")
        if not self.google_client_id:
            errors.append("GOOGLE_CLIENT_ID must be set in production")
        if not self.google_client_secret:
            errors.append("GOOGLE_CLIENT_SECRET must be set in production")
        if not self.auth_cookie_secure:
            errors.append("AUTH_COOKIE_SECURE must be true in production")
        _dev_prefixes = ("http://localhost", "http://127.0.0.1")
        dev_origins = [o for o in self.cors_allow_origins if o.startswith(_dev_prefixes)]
        if not self.cors_allow_origins:
            errors.append("CORS_ALLOW_ORIGINS must not be empty in production")
        elif dev_origins:
            errors.append(
                f"CORS_ALLOW_ORIGINS contains development origins in production: {dev_origins}"
            )
        if errors:
            detail = "\n".join(f"  - {e}" for e in errors)
            raise ValueError(f"Production configuration errors:\n{detail}")
        return self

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
