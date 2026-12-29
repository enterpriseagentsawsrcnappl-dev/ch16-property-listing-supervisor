"""Runtime settings, read from environment variables (12-factor)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LISTING_", extra="ignore")

    database_url: str | None = None          # None: in-memory store (tests, local demo)
    model_provider: str = "offline"          # "offline" or "bedrock" (copy and photo labels)
    bedrock_model_id: str = "anthropic.claude-3-5-haiku-20241022-v1:0"
    aws_region: str = "us-east-1"
    max_photos: int = 20                     # PRD FR1: up to 20 photos per listing
    draft_budget_seconds: float = 90.0       # PRD acceptance: a draft in under 90 seconds


@lru_cache
def get_settings() -> Settings:
    return Settings()
