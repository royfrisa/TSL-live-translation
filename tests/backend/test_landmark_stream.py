"""Protocol 1.0 landmark stream tests: validation, acks, ordering, limits.

The contract fixtures under tests/fixtures/ are also loaded by the frontend
tests, so TypeScript and Pydantic validation cannot drift apart silently.
"""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.main import create_app
from app.schemas.landmark_stream import FrameAck, LandmarkFrameMessage, StreamError

WS_URL = "/ws/landmarks"
ALLOWED_ORIGIN = "http://localhost:5173"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def make_frame(**overrides: Any) -> dict[str, Any]:
    frame = load_fixture("landmark_frame_v1")
    frame.update(overrides)
    return frame


def connect(client: TestClient, origin: str | None = ALLOWED_ORIGIN):
    headers = {"origin": origin} if origin is not None else {}
    return client.websocket_connect(WS_URL, headers=headers)


def assert_stream_error(
    error: dict[str, Any], expected_code: str, *, stream_id: str | None = None
) -> None:
    StreamError.model_validate(error)
    assert error["schema_version"] == "1.0"
    assert error["type"] == "error"
    assert error["code"] == expected_code
    assert error["message"]
    if stream_id is not None:
        assert error["stream_id"] == stream_id
    # Sanitized details only: never raw input values.
    for detail in error["details"]:
        assert set(detail) == {"loc", "msg", "type"}


# --------------------------------------------------------------------------- #
# Origin policy
# --------------------------------------------------------------------------- #


def test_authorized_origin_can_connect(client: TestClient) -> None:
    with connect(client) as websocket:
        websocket.send_json(make_frame())
        assert websocket.receive_json()["type"] == "frame_ack"


def test_rejects_unauthorized_origin(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect):
        with connect(client, origin="https://evil.example.org") as websocket:
            websocket.receive_json()


def test_rejects_origin_with_wrong_port(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect):
        with connect(client, origin="http://localhost:9999") as websocket:
            websocket.receive_json()


def test_missing_origin_is_allowed_by_local_default(client: TestClient) -> None:
    with connect(client, origin=None) as websocket:
        websocket.send_json(make_frame())
        assert websocket.receive_json()["type"] == "frame_ack"


def test_missing_origin_can_be_disallowed() -> None:
    settings = Settings(_env_file=None, app_env="production", ws_allow_missing_origin=False)
    with TestClient(create_app(settings)) as client:
        with pytest.raises(WebSocketDisconnect):
            with connect(client, origin=None) as websocket:
                websocket.receive_json()
        # Authorized browser origins still work.
        with connect(client) as websocket:
            websocket.send_json(make_frame())
            assert websocket.receive_json()["type"] == "frame_ack"


# --------------------------------------------------------------------------- #
# Valid frames and acknowledgements
# --------------------------------------------------------------------------- #


def test_shared_contract_fixture_is_accepted(client: TestClient) -> None:
    frame = load_fixture("landmark_frame_v1")
    LandmarkFrameMessage.model_validate(frame)

    with connect(client) as websocket:
        websocket.send_json(frame)
        ack = websocket.receive_json()

    FrameAck.model_validate(ack)
    assert set(ack) == {
        "schema_version",
        "type",
        "stream_id",
        "acknowledged_sequence",
        "status",
        "received_at_ms",
    }
    assert ack["stream_id"] == frame["stream_id"]
    assert ack["acknowledged_sequence"] == frame["sequence"]
    assert ack["status"] == "accepted"
    assert isinstance(ack["received_at_ms"], int) and ack["received_at_ms"] > 0
    # An ack is not a prediction.
    assert "gloss_id" not in ack
    assert "confidence" not in ack


def test_ack_fixture_matches_schema() -> None:
    FrameAck.model_validate(load_fixture("frame_ack_v1"))


def test_multiple_valid_frames_are_acknowledged_in_order(client: TestClient) -> None:
    with connect(client) as websocket:
        for sequence in range(5):
            websocket.send_json(make_frame(sequence=sequence))
            ack = websocket.receive_json()
            assert ack["acknowledged_sequence"] == sequence
            assert ack["status"] == "accepted"


def test_optional_face_data_is_accepted(client: TestClient) -> None:
    face_only_blendshapes = make_frame(
        detection={"hand_count": 0, "pose_detected": False, "face_detected": True},
        hands=[],
        pose=None,
        face={
            "landmarks": None,
            "blendshapes": [{"category_name": "mouthSmileLeft", "score": 0.4}],
        },
    )
    with connect(client) as websocket:
        websocket.send_json(face_only_blendshapes)
        assert websocket.receive_json()["status"] == "accepted"

    with_face_landmarks = make_frame(
        detection={"hand_count": 0, "pose_detected": False, "face_detected": True},
        hands=[],
        pose=None,
        face={"landmarks": make_frame()["pose"]["landmarks"], "blendshapes": []},
    )
    with connect(client) as websocket:
        websocket.send_json(with_face_landmarks)
        assert websocket.receive_json()["status"] == "accepted"


# --------------------------------------------------------------------------- #
# Sequence handling
# --------------------------------------------------------------------------- #


def test_duplicate_and_out_of_order_sequences(client: TestClient) -> None:
    with connect(client) as websocket:
        websocket.send_json(make_frame(sequence=5))
        assert websocket.receive_json()["status"] == "accepted"

        websocket.send_json(make_frame(sequence=5))
        duplicate = websocket.receive_json()
        assert duplicate["status"] == "duplicate"
        assert duplicate["acknowledged_sequence"] == 5

        websocket.send_json(make_frame(sequence=4))
        old = websocket.receive_json()
        assert old["status"] == "out_of_order"
        assert old["acknowledged_sequence"] == 5

        websocket.send_json(make_frame(sequence=6))
        assert websocket.receive_json()["status"] == "accepted"


def test_sequence_state_is_reset_per_connection(client: TestClient) -> None:
    with connect(client) as websocket:
        websocket.send_json(make_frame(sequence=10))
        assert websocket.receive_json()["status"] == "accepted"

    with connect(client) as websocket:
        websocket.send_json(make_frame(sequence=10))
        assert websocket.receive_json()["status"] == "accepted"


def test_new_stream_id_resets_sequence_state(client: TestClient) -> None:
    with connect(client) as websocket:
        websocket.send_json(make_frame(sequence=10, stream_id="stream-first-01"))
        assert websocket.receive_json()["status"] == "accepted"

        websocket.send_json(make_frame(sequence=1, stream_id="stream-second-02"))
        ack = websocket.receive_json()
        assert ack["stream_id"] == "stream-second-02"
        assert ack["status"] == "accepted"


# --------------------------------------------------------------------------- #
# Invalid messages
# --------------------------------------------------------------------------- #


def _invalid_frames() -> list[tuple[str, dict[str, Any], str]]:
    base = make_frame()

    missing_stream = copy.deepcopy(base)
    del missing_stream["stream_id"]

    bad_stream = copy.deepcopy(base)
    bad_stream["stream_id"] = "bad stream!"

    short_hand = copy.deepcopy(base)
    short_hand["hands"][0]["landmarks"] = short_hand["hands"][0]["landmarks"][:20]

    extra_coordinate = copy.deepcopy(base)
    extra_coordinate["hands"][0]["landmarks"][0]["w"] = 1.0

    nan_coordinate = copy.deepcopy(base)
    nan_coordinate["hands"][0]["landmarks"][0]["x"] = float("nan")

    infinite_coordinate = copy.deepcopy(base)
    infinite_coordinate["pose"]["landmarks"][0]["z"] = float("inf")

    hand_count_mismatch = copy.deepcopy(base)
    hand_count_mismatch["detection"]["hand_count"] = 0

    pose_flag_mismatch = copy.deepcopy(base)
    pose_flag_mismatch["detection"]["pose_detected"] = False

    face_flag_mismatch = copy.deepcopy(base)
    face_flag_mismatch["detection"]["face_detected"] = True

    negative_sequence = copy.deepcopy(base)
    negative_sequence["sequence"] = -1

    negative_timestamp = copy.deepcopy(base)
    negative_timestamp["captured_at_ms"] = -5

    float_timestamp = copy.deepcopy(base)
    float_timestamp["captured_at_ms"] = 1.5

    string_timestamp = copy.deepcopy(base)
    string_timestamp["captured_at_ms"] = "yesterday"

    wrong_type = copy.deepcopy(base)
    wrong_type["type"] = "prediction"

    zero_video = copy.deepcopy(base)
    zero_video["video"] = {"width": 0, "height": 720}

    too_many_hands = copy.deepcopy(base)
    too_many_hands["hands"] = [base["hands"][0], base["hands"][0], base["hands"][0]]
    too_many_hands["detection"]["hand_count"] = 3

    return [
        ("missing stream_id", missing_stream, "invalid_message"),
        ("invalid stream_id", bad_stream, "invalid_message"),
        ("short hand landmark list", short_hand, "invalid_message"),
        ("unexpected coordinate", extra_coordinate, "invalid_message"),
        ("NaN coordinate", nan_coordinate, "invalid_message"),
        ("infinite coordinate", infinite_coordinate, "invalid_message"),
        ("hand count mismatch", hand_count_mismatch, "invalid_message"),
        ("pose flag mismatch", pose_flag_mismatch, "invalid_message"),
        ("face flag mismatch", face_flag_mismatch, "invalid_message"),
        ("negative sequence", negative_sequence, "invalid_message"),
        ("negative timestamp", negative_timestamp, "invalid_message"),
        ("float timestamp", float_timestamp, "invalid_message"),
        ("string timestamp", string_timestamp, "invalid_message"),
        ("wrong message type", wrong_type, "invalid_message"),
        ("zero video dimension", zero_video, "invalid_message"),
        ("too many hands", too_many_hands, "invalid_message"),
    ]


@pytest.mark.parametrize(
    ("label", "frame", "code"),
    _invalid_frames(),
    ids=[case[0] for case in _invalid_frames()],
)
def test_invalid_frames_are_rejected_safely(
    client: TestClient, label: str, frame: dict[str, Any], code: str
) -> None:
    with connect(client) as websocket:
        websocket.send_json(frame)
        error = websocket.receive_json()

        # The connection stays usable for valid frames.
        websocket.send_json(make_frame())
        follow_up = websocket.receive_json()

    assert_stream_error(error, code, stream_id=frame.get("stream_id") if isinstance(frame.get("stream_id"), str) and len(frame["stream_id"]) <= 64 else None)
    assert follow_up["status"] == "accepted"


def test_unsupported_schema_version(client: TestClient) -> None:
    with connect(client) as websocket:
        websocket.send_json(make_frame(schema_version="2.0"))
        error = websocket.receive_json()

    assert_stream_error(error, "unsupported_schema_version")


def test_invalid_json(client: TestClient) -> None:
    with connect(client) as websocket:
        websocket.send_text("{not json")
        error = websocket.receive_json()

    assert_stream_error(error, "invalid_json")


def test_binary_message(client: TestClient) -> None:
    with connect(client) as websocket:
        websocket.send_bytes(b"\x00\x01")
        error = websocket.receive_json()

    assert_stream_error(error, "unsupported_frame")


def test_oversized_message_is_rejected_and_connection_closed() -> None:
    settings = Settings(_env_file=None, app_env="test", ws_max_message_bytes=1024)
    with TestClient(create_app(settings)) as client:
        with connect(client) as websocket:
            websocket.send_text(json.dumps({"schema_version": "1.0", "padding": "x" * 2000}))
            error = websocket.receive_json()

            assert_stream_error(error, "payload_too_large")
            with pytest.raises(WebSocketDisconnect):
                websocket.receive_json()


def test_disconnect_is_handled_and_state_cleaned(client: TestClient) -> None:
    with connect(client) as websocket:
        websocket.send_json(make_frame(sequence=3))
        assert websocket.receive_json()["status"] == "accepted"
        websocket.close()

    assert client.get("/api/health").status_code == 200

    # A fresh connection starts from a clean stream state.
    with connect(client) as websocket:
        websocket.send_json(make_frame(sequence=0))
        assert websocket.receive_json()["status"] == "accepted"


def test_raw_landmark_values_are_not_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    marker = 0.987654321

    valid = make_frame()
    valid["hands"][0]["landmarks"][0]["x"] = marker

    invalid = copy.deepcopy(valid)
    invalid["hands"][0]["landmarks"] = invalid["hands"][0]["landmarks"][:3]

    with connect(client) as websocket:
        websocket.send_json(valid)
        websocket.receive_json()
        websocket.send_json(invalid)
        websocket.receive_json()

    assert str(marker) not in caplog.text
