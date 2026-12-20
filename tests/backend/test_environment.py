"""Smoke tests proving the backend test environment is wired up correctly."""

from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint_is_reachable() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
