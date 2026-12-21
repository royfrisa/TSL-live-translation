"""Configuration loading and validation tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import (
    DEFAULT_CORS_ORIGINS,
    Settings,
    get_settings,
    load_settings,
)


def test_defaults_match_local_development() -> None:
    settings = Settings(_env_file=None)

    assert settings.app_env == "development"
    assert settings.service_name == "tsl-caption-api"
    assert settings.api_title == "TSL Bilingual Caption API"
    assert settings.api_version == "0.1.0"
    assert settings.api_host == "127.0.0.1"
    assert settings.api_port == 8000
    assert settings.cors_origins == list(DEFAULT_CORS_ORIGINS)
    assert settings.cors_allow_credentials is True
    assert settings.cors_allow_methods == ["GET", "POST"]
    assert settings.ws_max_message_bytes == 262_144
    assert settings.ws_allow_missing_origin is True


def test_environment_variables_override_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SERVICE_NAME", "custom-caption-api")
    monkeypatch.setenv("API_TITLE", "Custom API")
    monkeypatch.setenv("API_VERSION", "1.2.3")
    monkeypatch.setenv("API_HOST", "0.0.0.0")
    monkeypatch.setenv("API_PORT", "9001")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.org, http://localhost:3000/")
    monkeypatch.setenv("CORS_ALLOW_CREDENTIALS", "false")

    settings = Settings(_env_file=None)

    assert settings.app_env == "production"
    assert settings.service_name == "custom-caption-api"
    assert settings.api_title == "Custom API"
    assert settings.api_version == "1.2.3"
    assert settings.api_host == "0.0.0.0"
    assert settings.api_port == 9001
    # Origins are trimmed, trailing slash removed, lower-cased, and de-duplicated.
    assert settings.cors_origins == ["https://app.example.org", "http://localhost:3000"]
    assert settings.cors_allow_credentials is False


def test_duplicate_origins_are_deduplicated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "http://localhost:5173,HTTP://LOCALHOST:5173,https://example.org",
    )

    settings = Settings(_env_file=None)

    assert settings.cors_origins == ["http://localhost:5173", "https://example.org"]


def test_load_settings_reads_dotenv_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_ENV=test\n"
        "API_PORT=8123\n"
        "CORS_ORIGINS=http://localhost:4100\n",
        encoding="utf-8",
    )

    settings = load_settings(env_file)

    assert settings.app_env == "test"
    assert settings.api_port == 8123
    assert settings.cors_origins == ["http://localhost:4100"]


def test_environment_variables_win_over_dotenv_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("API_PORT=8123\n", encoding="utf-8")
    monkeypatch.setenv("API_PORT", "9009")

    settings = load_settings(env_file)

    assert settings.api_port == 9009


def test_missing_dotenv_file_falls_back_to_defaults(tmp_path: Path) -> None:
    settings = load_settings(tmp_path / "does-not-exist.env")

    assert settings.app_env == "development"
    assert settings.api_port == 8000


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("APP_ENV", "staging"),
        ("APP_ENV", ""),
        ("API_PORT", "0"),
        ("API_PORT", "65536"),
        ("API_PORT", "not-a-number"),
        ("API_HOST", ""),
        ("SERVICE_NAME", ""),
        ("CORS_ALLOW_CREDENTIALS", "maybe"),
        ("CORS_ORIGINS", ""),
        ("CORS_ORIGINS", "   "),
        ("CORS_ORIGINS", "*"),
        ("CORS_ORIGINS", "http://localhost:5173,*"),
        ("CORS_ORIGINS", "ftp://example.org"),
        ("CORS_ORIGINS", "https://example.org/app"),
        ("CORS_ORIGINS", "https://example.org?x=1"),
        ("CORS_ORIGINS", "localhost:5173"),
        ("CORS_ORIGINS", "https://user:pass@example.org"),
        ("CORS_ORIGINS", "https://example.org:notaport"),
        ("WS_MAX_MESSAGE_BYTES", "0"),
        ("WS_MAX_MESSAGE_BYTES", "999999999"),
        ("WS_MAX_MESSAGE_BYTES", "not-a-number"),
        ("WS_ALLOW_MISSING_ORIGIN", "maybe"),
    ],
)
def test_invalid_configuration_is_rejected(
    monkeypatch: pytest.MonkeyPatch, variable: str, value: str
) -> None:
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_get_settings_is_cached_and_reflects_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_PORT", "8123")

    first = get_settings()
    assert first.api_port == 8123
    assert get_settings() is first

    # Cached instance is not rebuilt until the cache is cleared.
    monkeypatch.setenv("API_PORT", "8234")
    assert get_settings().api_port == 8123

    get_settings.cache_clear()
    assert get_settings().api_port == 8234


def test_module_runner_uses_configured_host_and_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.__main__ import main

    recorded: dict[str, object] = {}

    def fake_run(target: str, **kwargs: object) -> None:
        recorded["target"] = target
        recorded.update(kwargs)

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_HOST", "0.0.0.0")
    monkeypatch.setenv("API_PORT", "9100")
    monkeypatch.setattr("app.__main__.uvicorn.run", fake_run)

    main()

    assert recorded == {
        "target": "app.main:app",
        "host": "0.0.0.0",
        "port": 9100,
        "reload": False,
    }
