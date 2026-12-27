import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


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
    # NoDecode, because otherwise pydantic-settings only accepts JSON from the environment.
    cors_allow_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, v: object) -> list[str]:
        if isinstance(v, str) and v.strip().startswith("["):
            v = json.loads(v)
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        if isinstance(v, list):
            return v
        raise ValueError("CORS_ALLOW_ORIGINS must be a comma-separated string or list")

    # Google OAuth
    google_client_id: str = ""
    google_client_secret: str = ""

    # Let anyone with a Google account in. Otherwise only the emails below, separated by commas,
    # and none at all if it is empty.
    open_signup: bool = False
    beta_whitelist_emails: str = ""

    @property
    def invited_emails(self) -> set[str]:
        return {e.strip() for e in self.beta_whitelist_emails.lower().split(",") if e.strip()}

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

    # Decision model (card scoring); see evals/README.md. The key also pays for the writing
    # model and embeddings, which only run on OpenRouter. fal works for scripts/compare_scorers.py.
    decision_provider: Literal["openrouter", "fal"] = "openrouter"
    decision_api_key: str = ""
    # Judges whether each card fits. Most cards don't, so this one has to be cheap.
    decision_model: str = "typesafe/jev-1.16"
    # Rates the cards that fit and puts the best ones in order. Empty means decision_model.
    ranking_model: str = "google/gemini-decision-2"
    decision_timeout_seconds: float = Field(default=20.0, gt=0)
    # Send a second copy of a request that takes this long, and use whichever answers first.
    decision_backup_after_seconds: float = Field(default=3.0, gt=0)
    decision_cards_per_call: int = Field(default=20, ge=1)
    decision_max_questions_per_call: int = Field(default=400, ge=1)
    decision_max_concurrency: int = Field(default=20, ge=1)

    # Retries for decision and writing calls. A Retry-After header wins over the backoff.
    model_max_retries: int = Field(default=1, ge=0)
    model_retry_backoff_seconds: float = Field(default=1.0, ge=0)

    # Ranking
    # The ranking model checks this many of the best cards again before they are put in order,
    # because the cheaper judging model lets in some that only look right.
    ranking_second_look: int = Field(default=60, ge=0)
    ranking_finalists: int = Field(default=40, ge=1)
    # True: every card that does the job ranks above every card that only helps.
    # False: a great helper can beat a weak card that does it.
    ranking_does_before_helps: bool = True

    # Writing model: plans where to look and writes the reasons
    writer_model: str = "deepseek/deepseek-v4.1-flash-1214"
    # "fastest" uses the quickest host under the price caps, because a search waits for every
    # word this model writes. "balanced" lets OpenRouter weigh price and speed.
    writer_routing: Literal["fastest", "balanced"] = "fastest"
    writer_max_input_price: float = Field(default=0.10, gt=0)  # USD per million tokens
    writer_max_output_price: float = Field(default=0.50, gt=0)
    writer_timeout_seconds: float = Field(default=45.0, gt=0)
    writer_backup_after_seconds: float = Field(default=5.0, gt=0)

    # Our own copy of the cards
    card_data_dir: str = "data/cards"
    card_refresh_hours: float = Field(default=24.0, gt=0)
    card_data_wait_seconds: float = Field(default=180.0, ge=0)
    embedding_model: str = "openai/text-embedding-3-small"
    embedding_dimensions: int = Field(default=512, ge=1)
    embedding_timeout_seconds: float = Field(default=60.0, gt=0)
    embedding_max_retries: int = Field(default=3, ge=0)

    # Search loop
    card_search_max_rounds: int = Field(default=10, ge=1)
    # A search always hears back from the writing model this often before it may stop.
    card_search_min_rethinks: int = Field(default=1, ge=0)
    # Smaller rounds save little and lose good cards. Replaying 21 real searches with half as many
    # cards per round lost 4% of the top 20 and 9% of the top 40.
    card_search_planned_cards: int = Field(default=400, ge=1)  # When there are new ideas
    card_search_round_cards: int = Field(default=200, ge=1)
    # If the filters leave this many cards or fewer, judge them all instead of searching.
    card_search_judge_all_limit: int = Field(default=1500, ge=0)
    card_search_top_size: int = Field(default=20, ge=1)
    card_search_spot_check_cards: int = Field(default=60, ge=0)
    search_max_angles_per_focus: int = Field(default=3, ge=1)

    search_query_max_length: int = Field(default=500, ge=1)

    # Spending limits; see app/search/limits.py. A day is the last 24 hours.
    searches_per_user_per_day: int = Field(default=20, ge=1)
    site_daily_budget_usd: float = Field(default=5.0, gt=0)
    max_running_searches: int = Field(default=3, ge=1)
    # Stop a search that takes this long. A typical one takes about 15 seconds.
    search_max_seconds: float = Field(default=300.0, gt=0)
    # What to assume a search costs until it finishes. A typical one costs about $0.02.
    search_cost_reserve_usd: float = Field(default=0.05, ge=0)

    # How long a new connection may wait before it asks for a search
    ws_start_timeout_seconds: float = Field(default=15.0, gt=0)

    @model_validator(mode="after")
    def _enforce_production_requirements(self) -> "Settings":
        if not self.is_production:
            return self
        errors: list[str] = []
        if not self.decision_api_key:
            errors.append("DECISION_API_KEY must be set in production")
        if self.decision_provider != "openrouter":
            errors.append("DECISION_PROVIDER must be openrouter in production")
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


@lru_cache
def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]
