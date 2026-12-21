"""Shared fixtures for backend tests.

Tests never read the developer's local ``.env`` file or ambient backend
environment variables unless a test explicitly sets them, so results are
deterministic on every machine and in CI.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app

_MANAGED_ENV_VARS = (
    "APP_ENV",
    "SERVICE_NAME",
    "API_TITLE",
    "API_VERSION",
    "API_HOST",
    "API_PORT",
    "CORS_ORIGINS",
    "CORS_ALLOW_CREDENTIALS",
    "CORS_ALLOW_METHODS",
    "WS_MAX_MESSAGE_BYTES",
    "WS_ALLOW_MISSING_ORIGIN",
)


@pytest.fixture(autouse=True)
def clean_settings_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in _MANAGED_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        cors_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    )


@pytest.fixture
def app(test_settings: Settings) -> FastAPI:
    return create_app(test_settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
