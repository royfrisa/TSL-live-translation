"""CORS middleware behaviour tests."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

ALLOWED_ORIGIN = "http://localhost:5173"


def test_allowed_origin_is_echoed(client: TestClient) -> None:
    response = client.get("/api/health", headers={"Origin": ALLOWED_ORIGIN})

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert response.headers["access-control-allow-credentials"] == "true"


def test_second_default_origin_is_allowed(client: TestClient) -> None:
    origin = "http://127.0.0.1:5173"

    response = client.get("/api/health", headers={"Origin": origin})

    assert response.headers["access-control-allow-origin"] == origin


def test_disallowed_origin_receives_no_cors_headers(client: TestClient) -> None:
    response = client.get("/api/health", headers={"Origin": "https://evil.example.org"})

    # The request is still served, but without Access-Control-Allow-Origin the
    # browser refuses to expose the response to the calling page. (Other
    # Access-Control-* headers without Allow-Origin are ignored by browsers.)
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_preflight_for_allowed_origin_succeeds(client: TestClient) -> None:
    response = client.options(
        "/api/health",
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert "GET" in response.headers["access-control-allow-methods"]


def test_preflight_for_disallowed_origin_is_rejected(client: TestClient) -> None:
    response = client.options(
        "/api/health",
        headers={
            "Origin": "https://evil.example.org",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_preflight_for_disallowed_method_is_rejected(client: TestClient) -> None:
    response = client.options(
        "/api/health",
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "DELETE",
        },
    )

    assert response.status_code == 400
    allowed_methods = response.headers.get("access-control-allow-methods", "")
    assert "DELETE" not in allowed_methods


def test_cors_origins_come_from_injected_settings() -> None:
    settings = Settings(
        _env_file=None,
        app_env="test",
        cors_origins=["https://sign.example.org"],
    )

    with TestClient(create_app(settings)) as client:
        allowed = client.get("/api/health", headers={"Origin": "https://sign.example.org"})
        default_origin = client.get("/api/health", headers={"Origin": ALLOWED_ORIGIN})

    assert allowed.headers["access-control-allow-origin"] == "https://sign.example.org"
    assert "access-control-allow-origin" not in default_origin.headers
