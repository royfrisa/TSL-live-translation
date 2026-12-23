"""Shared fixtures for backend tests.

Tests never read the developer's local ``.env`` file or ambient backend
environment variables unless a test explicitly sets them, so results are
deterministic on every machine and in CI.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app
from app.schemas.landmark_stream import LandmarkFrameMessage

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"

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
    "INFERENCE_PROVIDER",
    "MODEL_ARTIFACT_DIR",
    "MODEL_VERSION_EXPECTED",
    "ML_SRC_PATH",
    "INFERENCE_WINDOW_FRAMES",
    "INFERENCE_MIN_FRAMES",
    "INFERENCE_MAX_BUFFER_FRAMES",
    "INFERENCE_MAX_SESSIONS",
    "INFERENCE_SESSION_TTL_SECONDS",
    "INFERENCE_MAX_CONCURRENT",
    "INFERENCE_MAX_WORKERS",
    "GLOSS_REGISTRY_PATH",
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


@pytest.fixture
def frame_factory() -> Callable[..., LandmarkFrameMessage]:
    """Build validated v1 landmark frames from the shared contract fixture."""

    base = json.loads((FIXTURES_DIR / "landmark_frame_v1.json").read_text(encoding="utf-8"))

    def make(
        *,
        sequence: int = 0,
        stream_id: str = "stream-demo-0001",
        **overrides: object,
    ) -> LandmarkFrameMessage:
        data = copy.deepcopy(base)
        data.update(overrides)
        data["sequence"] = sequence
        data["stream_id"] = stream_id
        return LandmarkFrameMessage.model_validate(data)

    return make


@pytest.fixture
def test_registry_path() -> Path:
    """Synthetic gloss registry fixture (never real TSL vocabulary)."""

    return FIXTURES_DIR / "gloss_registry_test.json"
