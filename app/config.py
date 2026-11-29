"""Settings read from the environment (names from monedasegura-infra/docker-compose.yml)."""

from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Empty means "not configured": every protected request is then rejected (fail closed).
    scoring_service_token: str = ""
    s3_endpoint: str | None = None
    s3_bucket: str = "models"
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_region: str = "us-east-1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
