"""
Runtime configuration for the MCP ↔ backend bridge.

Design: use environment variables so deployments can inject secrets without
hard-coding; optional per-tool `access_token` overrides the default JWT for
multi-tenant or short-lived sessions from the host application.
"""

from functools import lru_cache

from pydantic import Field
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Important: `env_file` is resolved relative to the *current working directory* by default.
    # In production (systemd/docker/pm2), CWD is often NOT the repo root. We therefore load
    # `.env` from the project root (relative to this file) and also fall back to CWD.
    _project_root = Path(__file__).resolve().parents[1]

    model_config = SettingsConfigDict(
        env_prefix="MAZELTOV_",
        env_file=(str(_project_root / ".env"), ".env"),
        extra="ignore",
    )

    # Base URL of the MazelTov API (from openapi servers / deployment)
    api_base_url: str = Field(
        default="http://localhost:3000",
        description="Backend origin, e.g. https://api.example.com",
    )

    # Default JWT for tools that require auth (optional if callers pass access_token)
    api_access_token: str | None = Field(default=None)

    # Optional i18n / timezone headers from OpenAPI security schemes
    lang: str = Field(default="en")
    timezone: str = Field(default="UTC")

    request_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    max_retries: int = Field(default=3, ge=1, le=8)

    # Bound list payloads for LLM context (OpenAPI often returns paginated arrays)
    max_response_items: int = Field(default=8, ge=1, le=20)


@lru_cache
def get_settings() -> Settings:
    return Settings()
