"""Configuration loaded from environment variables (or a .env file)."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JENKINS_", env_file=".env", extra="ignore")

    url: str
    username: str
    api_token: SecretStr
    verify_ssl: bool = True
    timeout: float = 30.0


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
