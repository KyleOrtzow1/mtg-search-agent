from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Database
    database_url: str = "postgresql+asyncpg://mtg_search:changeme@localhost:5432/mtg_search"

    # OpenAI
    openai_api_key: str = ""

    # Google OAuth
    google_client_id: str = ""
    google_client_secret: str = ""

    # JWT
    jwt_secret: str = "dev-secret-change-in-production"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7

    # LLM Models
    query_generator_model: str = "gpt-5.4-mini"
    evaluation_model: str = "gpt-5.4-nano"

    # Search Loop
    max_search_loops: int = 5
    evaluation_batch_size: int = 10
    max_results_per_search: int = 500

    # Scryfall
    scryfall_rate_limit_ms: int = 100
    scryfall_max_pages: int = 2

    # Results
    top_cards_to_display: int = 15

    # Tag Search
    tag_fuzzy_threshold: int = 60
    tag_max_results: int = 10


@lru_cache
def get_settings() -> Settings:
    return Settings()
