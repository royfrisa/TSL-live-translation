"""Consistent HTTP error handling tests."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.config import Settings
from app.main import create_app
from app.schemas.common import ErrorResponse


class EchoPayload(BaseModel):
    count: int = Field(ge=0)


@pytest.fixture
def echo_app(test_settings: Settings) -> FastAPI:
    """App with a test-only validating route so the 422 handler can be exercised."""

    application = create_app(test_settings)

    @application.post("/api/test/echo")
    async def echo(payload: EchoPayload) -> dict[str, int]:
        return {"count": payload.count}

    @application.get("/api/test/http-error")
    async def http_error() -> None:
        raise HTTPException(status_code=409, detail="Already exists.")

    @application.get("/api/test/server-error")
    async def server_error() -> None:
        raise HTTPException(status_code=503, detail="Sensitive upstream host: db-internal:5432")

    return application


@pytest.fixture
def echo_client(echo_app: FastAPI) -> TestClient:
    return TestClient(echo_app, raise_server_exceptions=False)


def test_unknown_route_returns_not_found_envelope(client: TestClient) -> None:
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"]
    assert "details" not in body["error"]
    ErrorResponse.model_validate(body)


def test_wrong_method_returns_method_not_allowed_envelope(client: TestClient) -> None:
    response = client.post("/api/health")

    assert response.status_code == 405
    assert response.headers["allow"] == "GET"
    body = response.json()
    assert body["error"]["code"] == "method_not_allowed"
    ErrorResponse.model_validate(body)


def test_valid_request_body_is_accepted(echo_client: TestClient) -> None:
    response = echo_client.post("/api/test/echo", json={"count": 3})

    assert response.status_code == 200
    assert response.json() == {"count": 3}


def test_invalid_request_body_returns_sanitized_validation_error(
    echo_client: TestClient,
) -> None:
    response = echo_client.post("/api/test/echo", json={"count": -5})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"] == "Request validation failed."
    details = body["error"]["details"]
    assert details, "validation details should be present"
    for detail in details:
        assert set(detail) == {"loc", "msg", "type"}
    assert any("count" in detail["loc"] for detail in details)
    # Raw input must never be echoed back.
    assert "-5" not in response.text
    ErrorResponse.model_validate(body)


def test_missing_required_field_returns_validation_error(echo_client: TestClient) -> None:
    response = echo_client.post("/api/test/echo", json={})

    assert response.status_code == 422
    details = response.json()["error"]["details"]
    assert any(detail["type"] == "missing" for detail in details)


def test_malformed_json_returns_validation_error(echo_client: TestClient) -> None:
    response = echo_client.post(
        "/api/test/echo",
        content="{this is not json",
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert "this is not json" not in response.text


def test_http_exception_detail_is_preserved_for_client_errors(
    echo_client: TestClient,
) -> None:
    response = echo_client.get("/api/test/http-error")

    assert response.status_code == 409
    assert response.json() == {
        "error": {"code": "conflict", "message": "Already exists."}
    }


def test_server_side_http_exception_does_not_leak_details(
    echo_client: TestClient,
) -> None:
    response = echo_client.get("/api/test/server-error")

    assert response.status_code == 503
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Internal server error."}
    }
    assert "db-internal" not in response.text


def test_unhandled_exception_returns_generic_500(
    echo_app: FastAPI, test_settings: Settings
) -> None:
    @echo_app.get("/api/test/boom")
    async def boom() -> None:
        raise RuntimeError("secret connection string postgres://user:pw@host/db")

    with TestClient(echo_app, raise_server_exceptions=False) as client:
        response = client.get("/api/test/boom")

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "An unexpected internal error occurred.",
        }
    }
    assert "secret" not in response.text
    assert "postgres" not in response.text
    assert "RuntimeError" not in response.text
    assert "Traceback" not in response.text
