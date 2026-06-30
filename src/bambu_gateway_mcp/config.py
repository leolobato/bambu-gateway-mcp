from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gateway_base_url: str = ""
    request_timeout: float = 30.0
    # When True (default), start_print asks for explicit confirmation via
    # elicitation. Set False for MCP clients that don't support elicitation —
    # start_print then prints directly (the not-sliced guard still applies).
    require_print_confirmation: bool = True


def load_settings() -> Settings:
    return Settings()
