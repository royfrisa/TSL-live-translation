"""Health endpoint tests."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.schemas.health import HealthResponse


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {
        "status": "ok",
        "service": "tsl-caption-api",
        "version": "0.1.0",
        "environment": "test",
        "model": "not_configured",
    }


def test_health_response_matches_schema(client: TestClient) -> None:
    payload = HealthResponse.model_validate(client.get("/api/health").json())

    assert payload.status == "ok"
    assert payload.model == "not_configured"
    assert payload.service == "tsl-caption-api"
    assert payload.environment == "test"


def test_health_reflects_injected_settings() -> None:
    custom = Settings(
        _env_file=None,
        app_env="production",
        service_name="custom-api",
        api_version="2.3.4",
    )

    with TestClient(create_app(custom)) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "custom-api",
        "version": "2.3.4",
        "environment": "production",
        "model": "not_configured",
    }


def test_create_app_applies_settings_metadata() -> None:
    custom = Settings(
        _env_file=None,
        api_title="Custom Caption API",
        api_version="9.9.9",
    )

    application = create_app(custom)

    assert application.title == "Custom Caption API"
    assert application.version == "9.9.9"
    assert application.state.settings is custom
