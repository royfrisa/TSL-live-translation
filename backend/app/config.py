"""Typed application configuration.

Every backend environment variable is declared, validated, and documented here
instead of being read ad hoc across the codebase. Values are resolved from
process environment variables first and then from the repository-root ``.env``
file, so environment variables always win over file values.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

AppEnvironment = Literal["development", "test", "production"]

# backend/app/config.py -> backend/app -> backend -> repository root
DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

DEFAULT_CORS_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _normalize_origin(origin: str) -> str:
    """Validate one CORS origin (scheme://host[:port]) and return it normalized."""

    candidate = origin.strip()
    if candidate == "*":
        raise ValueError("wildcard '*' is not allowed; list explicit origins")

    parts = urlsplit(candidate)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError(f"{origin!r} is not a valid http(s) origin")
    if parts.username or parts.password:
        raise ValueError(f"{origin!r} must not contain credentials")
    if parts.path not in {"", "/"} or parts.query or parts.fragment:
        raise ValueError(f"{origin!r} must be an origin without path, query, or fragment")
    try:
        parts.port
    except ValueError as exc:
        raise ValueError(f"{origin!r} has an invalid port") from exc

    return f"{parts.scheme.lower()}://{parts.netloc.lower()}"


class Settings(BaseSettings):
    """Validated backend settings loaded from environment variables / ``.env``."""

    model_config = SettingsConfigDict(
        # The env file is supplied explicitly by ``load_settings``.
        env_file=None,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application environment: development | test | production
    app_env: AppEnvironment = "development"

    # API configuration
    service_name: str = Field(default="tsl-caption-api", min_length=1, max_length=64)
    api_title: str = Field(default="TSL Bilingual Caption API", min_length=1, max_length=120)
    api_version: str = Field(default="0.1.0", min_length=1, max_length=32)
    api_host: str = Field(default="127.0.0.1", min_length=1, max_length=255)
    api_port: int = Field(default=8000, ge=1, le=65535)

    # CORS: comma-separated list of origins, e.g.
    # CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_CORS_ORIGINS)
    )
    cors_allow_credentials: bool = True
    cors_allow_methods: list[str] = Field(default_factory=lambda: ["GET", "POST"])

    # WebSocket landmark stream
    # 256 KiB default: a full hand+pose frame is a few tens of KiB, leaving a
    # wide safety margin while bounding memory per message.
    ws_max_message_bytes: int = Field(default=262_144, ge=1_024, le=16_777_216)
    # Browsers always send Origin; allow origin-less clients (CLI diagnostics)
    # only as a deliberate local-development policy. Set false in production.
    ws_allow_missing_origin: bool = True

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, str):
            raw_items = value.split(",")
        elif isinstance(value, (list, tuple)):
            raw_items = [str(item) for item in value]
        else:
            raise ValueError("CORS_ORIGINS must be a comma-separated list of origins")

        origins: list[str] = []
        for raw in raw_items:
            if not raw.strip():
                continue
            origin = _normalize_origin(raw)
            if origin not in origins:
                origins.append(origin)

        if not origins:
            raise ValueError("at least one CORS origin is required")
        return origins


def load_settings(env_file: str | Path | None = DEFAULT_ENV_FILE) -> Settings:
    """Build settings from the environment, optionally reading ``env_file``."""

    return Settings(_env_file=env_file)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings instance (cached)."""

    return load_settings()
