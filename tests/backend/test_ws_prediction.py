"""WebSocket prediction-event integration tests (mock provider only).

These exercise the inference infrastructure with a clearly identified mock
adapter. They are NOT tests of real TSL recognition.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.ml.model_adapter import MockModelAdapter
from app.schemas.landmark_stream import LandmarkFrameMessage

WS_URL = "/ws/landmarks"
ORIGIN = "http://localhost:5173"

FrameFactory = Callable[..., LandmarkFrameMessage]


def make_client(**overrides: object) -> TestClient:
    return TestClient(create_app(Settings(_env_file=None, app_env="test", **overrides)))


def connect(client: TestClient):
    return client.websocket_connect(WS_URL, headers={"origin": ORIGIN})


def test_mock_prediction_is_a_separate_event(frame_factory: FrameFactory) -> None:
    with make_client(
        inference_provider="mock", inference_window_frames=2, inference_min_frames=2
    ) as client:
        with connect(client) as websocket:
            websocket.send_json(frame_factory(sequence=0).model_dump())
            first_ack = websocket.receive_json()

            websocket.send_json(frame_factory(sequence=1).model_dump())
            second_ack = websocket.receive_json()
            prediction = websocket.receive_json()

    assert first_ack["type"] == "frame_ack"
    assert second_ack["type"] == "frame_ack"
    assert prediction["type"] == "sign_prediction"
    assert prediction["is_mock"] is True
    assert prediction["status"] == "recognized"
    assert prediction["gloss_id"].startswith("MOCK_")
    assert prediction["sequence_start"] == 0
    assert prediction["sequence_end"] == 1
    # No translation is produced in this milestone.
    assert "thai_caption" not in prediction
    assert "english_caption" not in prediction


def test_no_prediction_without_a_configured_model(frame_factory: FrameFactory) -> None:
    with make_client() as client:
        with connect(client) as websocket:
            websocket.send_json(frame_factory(sequence=0).model_dump())
            assert websocket.receive_json()["type"] == "frame_ack"

            websocket.send_json(frame_factory(sequence=1).model_dump())
            # If a prediction had been emitted, it would arrive before this ack.
            assert websocket.receive_json()["type"] == "frame_ack"


def test_model_status_endpoint_defaults_to_not_configured() -> None:
    with make_client() as client:
        response = client.get("/api/model/status")

    assert response.status_code == 200
    assert response.json() == {
        "provider": "none",
        "status": "not_configured",
        "model_id": None,
        "model_version": None,
        "feature_schema_version": None,
        "is_mock": False,
        "detail": None,
    }


def test_model_status_endpoint_reports_mock() -> None:
    with make_client(inference_provider="mock") as client:
        body = client.get("/api/model/status").json()

    assert body["provider"] == "mock"
    assert body["status"] == "ready"
    assert body["is_mock"] is True
    assert body["model_id"] == "mock-landmark-classifier"


def test_inference_failure_does_not_break_the_stream(
    frame_factory: FrameFactory,
    monkeypatch,
    caplog,
) -> None:
    marker = 0.987654321

    def failing_predict(self, features) -> None:
        raise RuntimeError("model exploded")

    monkeypatch.setattr(MockModelAdapter, "predict", failing_predict)
    caplog.set_level(logging.DEBUG)

    with make_client(
        inference_provider="mock", inference_window_frames=2, inference_min_frames=2
    ) as client:
        with connect(client) as websocket:
            frame = frame_factory(sequence=0)
            frame.hands[0].landmarks[0].x = marker
            websocket.send_json(frame.model_dump())
            assert websocket.receive_json()["type"] == "frame_ack"

            websocket.send_json(frame_factory(sequence=1).model_dump())
            assert websocket.receive_json()["type"] == "frame_ack"

            # The connection is still usable after the failure.
            websocket.send_json(frame_factory(sequence=2).model_dump())
            assert websocket.receive_json()["type"] == "frame_ack"

    # Failure details are logged without landmark data.
    assert str(marker) not in caplog.text
