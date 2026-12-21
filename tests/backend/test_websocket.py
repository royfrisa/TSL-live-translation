"""WebSocket /ws/landmarks contract and resilience tests."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.schemas.landmarks import PredictionResponse, WebSocketErrorResponse

WS_URL = "/ws/landmarks"


def make_packet(**overrides: Any) -> dict[str, Any]:
    packet: dict[str, Any] = {
        "schema_version": "0.1",
        "session_id": "test-session",
        "frame_index": 0,
        "timestamp_ms": 1000,
        "landmarks": {"hands": []},
        "tracking": {
            "hand_count": 1,
            "pose_detected": False,
            "face_detected": False,
        },
    }
    packet.update(overrides)
    return packet


def test_connection_accepts_and_returns_model_not_configured(client: TestClient) -> None:
    with client.websocket_connect(WS_URL) as websocket:
        websocket.send_json(make_packet())

        data = websocket.receive_json()

    assert data == {
        "schema_version": "0.1",
        "type": "prediction",
        "status": "model_not_configured",
        "gloss_id": None,
        "confidence": None,
        "thai_caption": None,
        "english_caption": None,
        "model_version": None,
    }
    PredictionResponse.model_validate(data)


def test_no_hands_returns_no_sign_detected(client: TestClient) -> None:
    with client.websocket_connect(WS_URL) as websocket:
        websocket.send_json(make_packet(tracking={"hand_count": 0}))

        data = websocket.receive_json()

    assert data["type"] == "prediction"
    assert data["status"] == "no_sign_detected"
    assert data["gloss_id"] is None
    PredictionResponse.model_validate(data)


def test_multiple_packets_on_one_connection(client: TestClient) -> None:
    with client.websocket_connect(WS_URL) as websocket:
        for frame_index in range(3):
            websocket.send_json(make_packet(frame_index=frame_index))
            assert websocket.receive_json()["status"] == "model_not_configured"


@pytest.mark.parametrize(
    "payload",
    [
        {"schema_version": "0.1"},
        make_packet(session_id=""),
        make_packet(frame_index=-1),
        make_packet(timestamp_ms=-10),
        make_packet(tracking={"hand_count": 3}),
        make_packet(landmarks="not-an-object"),
    ],
)
def test_invalid_payload_returns_structured_error_and_keeps_connection_open(
    client: TestClient, payload: dict[str, Any]
) -> None:
    with client.websocket_connect(WS_URL) as websocket:
        websocket.send_json(payload)
        error = websocket.receive_json()

        # The stream must remain usable after invalid input.
        websocket.send_json(make_packet())
        follow_up = websocket.receive_json()

    assert error["schema_version"] == "0.1"
    assert error["type"] == "error"
    assert error["status"] == "invalid_packet"
    assert error["message"]
    assert error["detail"], "validation details should be present"
    for detail in error["detail"]:
        assert set(detail) == {"loc", "msg", "type"}
    WebSocketErrorResponse.model_validate(error)
    assert follow_up["status"] == "model_not_configured"


def test_validation_error_does_not_echo_raw_input(client: TestClient) -> None:
    secret = "secret-value-should-not-be-echoed"
    payload = make_packet(schema_version=secret)

    with client.websocket_connect(WS_URL) as websocket:
        websocket.send_json(payload)
        error = websocket.receive_json()

    assert error["type"] == "error"
    assert error["code"] == "unsupported_schema_version"
    assert secret not in str(error)


def test_unsupported_schema_version_is_rejected(client: TestClient) -> None:
    payload = {
        "schema_version": "9.9",
        "session_id": "s",
        "frame_index": 0,
        "timestamp_ms": 0,
        "landmarks": {},
    }

    with client.websocket_connect(WS_URL) as websocket:
        websocket.send_json(payload)
        error = websocket.receive_json()

        websocket.send_json(make_packet())
        follow_up = websocket.receive_json()

    assert error["type"] == "error"
    assert error["code"] == "unsupported_schema_version"
    assert "1.0" in error["message"] and "0.1" in error["message"]
    assert follow_up["status"] == "model_not_configured"


def test_invalid_json_text_is_rejected_safely(client: TestClient) -> None:
    with client.websocket_connect(WS_URL) as websocket:
        websocket.send_text("{not valid json")
        error = websocket.receive_json()

        websocket.send_json(make_packet())
        follow_up = websocket.receive_json()

    assert error["type"] == "error"
    assert error["code"] == "invalid_json"
    assert error["message"] == "Message must be valid JSON."
    assert error["details"] == []
    assert follow_up["status"] == "model_not_configured"


def test_non_object_json_is_rejected_safely(client: TestClient) -> None:
    with client.websocket_connect(WS_URL) as websocket:
        websocket.send_text("[1, 2, 3]")
        error = websocket.receive_json()

        websocket.send_json(make_packet())
        follow_up = websocket.receive_json()

    assert error["type"] == "error"
    assert error["code"] == "invalid_message"
    assert follow_up["status"] == "model_not_configured"


def test_binary_frame_is_rejected_safely(client: TestClient) -> None:
    with client.websocket_connect(WS_URL) as websocket:
        websocket.send_bytes(b"\x00\x01\x02")
        error = websocket.receive_json()

        websocket.send_json(make_packet())
        follow_up = websocket.receive_json()

    assert error["type"] == "error"
    assert error["code"] == "unsupported_frame"
    assert "Binary frames" in error["message"]
    assert follow_up["status"] == "model_not_configured"


def test_failing_inference_returns_internal_error_without_closing_stream(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing_predict(landmarks: dict[str, Any]) -> PredictionResponse:
        raise RuntimeError("model weights corrupt: /secret/path/model.pt")

    monkeypatch.setattr("app.api.websocket.predict", failing_predict)

    with client.websocket_connect(WS_URL) as websocket:
        websocket.send_json(make_packet())
        error = websocket.receive_json()

        # hand_count == 0 does not touch the adapter, so it still succeeds.
        websocket.send_json(make_packet(tracking={"hand_count": 0}))
        follow_up = websocket.receive_json()

    assert error["type"] == "error"
    assert error["status"] == "internal_error"
    assert error["message"] == "Failed to process landmark packet."
    assert error["detail"] == []
    assert "secret" not in str(error)
    assert "/secret/path" not in str(error)
    WebSocketErrorResponse.model_validate(error)
    assert follow_up["status"] == "no_sign_detected"


def test_inference_receives_packet_landmarks(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    received: list[dict[str, Any]] = []

    def recording_predict(landmarks: dict[str, Any]) -> PredictionResponse:
        received.append(landmarks)
        return PredictionResponse(status="model_not_configured")

    monkeypatch.setattr("app.api.websocket.predict", recording_predict)
    landmarks = {"hands": [{"x": 0.5, "y": 0.5}]}

    with client.websocket_connect(WS_URL) as websocket:
        websocket.send_json(make_packet(landmarks=landmarks))
        websocket.receive_json()

    assert received == [landmarks]


def test_client_disconnect_is_handled_cleanly(client: TestClient) -> None:
    with client.websocket_connect(WS_URL) as websocket:
        websocket.send_json(make_packet())
        websocket.receive_json()
        websocket.close()

    # The application stays healthy and accepts new connections afterwards.
    with client.websocket_connect(WS_URL) as second:
        second.send_json(make_packet())
        assert second.receive_json()["status"] == "model_not_configured"

    assert client.get("/api/health").status_code == 200


def test_disconnect_without_sending_anything_is_handled(client: TestClient) -> None:
    with client.websocket_connect(WS_URL):
        pass

    assert client.get("/api/health").status_code == 200
