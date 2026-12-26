from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings come from environment variables (see .env.example)."""

    # The repo-root .env when run from backend/; real env vars win (Docker sets them).
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "postgresql+psycopg://faq:faq@localhost:5432/faq"

    # "mock" runs without an API key (design doc section 3); "claude" calls the Claude API.
    llm_provider: str = "mock"
    # Optional: without it the SDK uses an `ant auth login` profile.
    anthropic_api_key: str = ""
    llm_model: str = "claude-opus-5-5"
    llm_effort: str = "medium"  # low | medium | high | xhigh | max
    llm_timeout_seconds: float = 30
    # Retries are done by the Anthropic SDK (backoff, honours retry-after).
    llm_max_retries: int = 2
    # Server-side fallback when the model declines a request (refusal).
    llm_refusal_fallback: bool = True

    log_level: str = "INFO"
    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
