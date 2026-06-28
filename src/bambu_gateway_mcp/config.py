from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gateway_base_url: str = ""
    gateway_token: str = ""
    request_timeout: float = 30.0


def load_settings() -> Settings:
    return Settings()
