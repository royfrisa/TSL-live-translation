"""WebSocket caption integration: prediction -> caption_update.

Uses the clearly identified mock inference provider and synthetic gloss
fixtures. These are not real TSL translations.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.schemas.landmark_stream import LandmarkFrameMessage
from app.schemas.prediction import SignPredictionEvent
from app.services.caption_service import CaptionService
from app.services.inference_service import InferenceOutcome, InferenceService

WS_URL = "/ws/landmarks"
ORIGIN = "http://localhost:5173"
MOCK_GLOSSES = ("MOCK_GREETING", "MOCK_THANK_YOU", "MOCK_UNKNOWN")

FrameFactory = Callable[..., LandmarkFrameMessage]


def write_mock_registry(path: Path) -> Path:
    entries = [
        {
            "gloss_id": gloss,
            "display_name": f"Synthetic {gloss}",
            "definition": "Synthetic definition for WebSocket tests only.",
            "thai_caption": f"[ทดสอบ] {gloss}",
            "english_caption": f"[TEST] {gloss}",
            "mapping_status": "approved",
            "review_status": "approved",
            "workflow_status": "published",
            "vocabulary_version": "0.0.1-test",
            "source_reference": "synthetic fixture",
            "linguistic_review": {
                "reviewer_id": "SYNTH_TSL_REVIEWER",
                "role": "tsl_reviewer",
                "qualification": "Synthetic qualification",
                "reviewed_at": "2026-01-01",
                "decision": "approved",
            },
            "translation_review": {
                "reviewer_id": "SYNTH_TRANSLATION_REVIEWER",
                "role": "translation_reviewer",
                "qualification": "Synthetic qualification",
                "reviewed_at": "2026-01-01",
                "decision": "approved",
            },
            "approval": {
                "approver_id": "SYNTH_APPROVER",
                "role": "approver",
                "approved_at": "2026-01-01",
            },
        }
        for gloss in MOCK_GLOSSES
    ]
    document = {
        "schema_version": "1.0",
        "vocabulary_version": "0.0.1-test",
        "notice": "SYNTHETIC TEST DATA",
        "entries": entries,
    }
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def make_client(**overrides: object) -> TestClient:
    return TestClient(create_app(Settings(_env_file=None, app_env="test", **overrides)))


def connect(client: TestClient):
    return client.websocket_connect(WS_URL, headers={"origin": ORIGIN})


def mock_inference_settings(registry_path: Path | None = None) -> dict[str, object]:
    settings: dict[str, object] = {
        "inference_provider": "mock",
        "inference_window_frames": 2,
        "inference_min_frames": 2,
    }
    if registry_path is not None:
        settings["gloss_registry_path"] = str(registry_path)
    return settings


def two_frames(frame_factory: FrameFactory) -> tuple[LandmarkFrameMessage, LandmarkFrameMessage]:
    return frame_factory(sequence=0), frame_factory(sequence=1)


def test_prediction_produces_caption_update(
    frame_factory: FrameFactory, tmp_path: Path
) -> None:
    registry_path = write_mock_registry(tmp_path / "gloss_registry.json")

    with make_client(**mock_inference_settings(registry_path)) as client:
        with connect(client) as websocket:
            first, second = two_frames(frame_factory)
            websocket.send_json(first.model_dump())
            assert websocket.receive_json()["type"] == "frame_ack"

            websocket.send_json(second.model_dump())
            ack = websocket.receive_json()
            prediction = websocket.receive_json()
            caption = websocket.receive_json()

    assert ack["type"] == "frame_ack"
    assert prediction["type"] == "sign_prediction"
    assert caption["type"] == "caption_update"
    assert caption["caption_status"] == "caption_ready"
    assert caption["thai_caption"].startswith("[ทดสอบ]")
    assert caption["english_caption"].startswith("[TEST]")
    # Association with the prediction it came from.
    assert caption["stream_id"] == prediction["stream_id"]
    assert caption["window_id"] == prediction["window_id"]
    assert caption["gloss_id"] == prediction["gloss_id"]
    assert caption["model_version"] == prediction["model_version"]
    assert caption["is_mock"] is True
    assert caption["prediction_timestamp_ms"] == second.captured_at_ms


def test_unknown_gloss_produces_explicit_status(
    frame_factory: FrameFactory,
) -> None:
    # Default registry has no entries, so every mock gloss is unknown.
    with make_client(**mock_inference_settings()) as client:
        with connect(client) as websocket:
            first, second = two_frames(frame_factory)
            websocket.send_json(first.model_dump())
            websocket.receive_json()
            websocket.send_json(second.model_dump())
            websocket.receive_json()  # ack
            prediction = websocket.receive_json()
            caption = websocket.receive_json()

    assert prediction["type"] == "sign_prediction"
    assert caption["caption_status"] == "unknown_gloss"
    assert caption["thai_caption"] is None
    assert caption["english_caption"] is None


def test_frame_ack_alone_never_creates_a_caption(frame_factory: FrameFactory) -> None:
    with make_client() as client:  # no model configured
        with connect(client) as websocket:
            first, second = two_frames(frame_factory)
            websocket.send_json(first.model_dump())
            assert websocket.receive_json()["type"] == "frame_ack"
            websocket.send_json(second.model_dump())
            assert websocket.receive_json()["type"] == "frame_ack"


def test_caption_service_failure_does_not_break_the_stream(
    frame_factory: FrameFactory, tmp_path: Path, monkeypatch
) -> None:
    registry_path = write_mock_registry(tmp_path / "gloss_registry.json")

    def failing_caption(self, prediction, *, prediction_timestamp_ms=None):
        raise RuntimeError("caption registry exploded")

    monkeypatch.setattr(CaptionService, "caption_for", failing_caption)

    with make_client(**mock_inference_settings(registry_path)) as client:
        with connect(client) as websocket:
            first, second = two_frames(frame_factory)
            websocket.send_json(first.model_dump())
            websocket.receive_json()
            websocket.send_json(second.model_dump())
            assert websocket.receive_json()["type"] == "frame_ack"
            assert websocket.receive_json()["type"] == "sign_prediction"
            # Connection remains usable; no caption event was emitted.
            websocket.send_json(frame_factory(sequence=2).model_dump())
            assert websocket.receive_json()["type"] == "frame_ack"


def test_caption_status_endpoint(tmp_path: Path) -> None:
    registry_path = write_mock_registry(tmp_path / "gloss_registry.json")

    with make_client(gloss_registry_path=str(registry_path)) as client:
        configured = client.get("/api/caption/status").json()

    with make_client() as client:
        default = client.get("/api/caption/status").json()

    assert configured == {
        "registry_loaded": True,
        "vocabulary_version": "0.0.1-test",
        "entry_count": 3,
        "approved_entry_count": 3,
        "phrase_mapping_count": 0,
        "detail": None,
    }
    assert default["registry_loaded"] is True
    assert default["vocabulary_version"] == "0.0.0"
    assert default["entry_count"] == 0
    assert default["phrase_mapping_count"] == 0


def test_missing_registry_is_reported_not_fatal(tmp_path: Path) -> None:
    with make_client(gloss_registry_path=str(tmp_path / "missing.json")) as client:
        status = client.get("/api/caption/status").json()
        health = client.get("/api/health")

    assert status["registry_loaded"] is False
    assert status["detail"] == "registry_load_failed"
    assert health.status_code == 200


def test_duplicate_prediction_never_emits_a_duplicate_caption(
    frame_factory: FrameFactory, tmp_path: Path, monkeypatch
) -> None:
    registry_path = write_mock_registry(tmp_path / "gloss_registry.json")
    repeated = SignPredictionEvent.model_validate(
        {
            "stream_id": "stream-demo-0001",
            "window_id": 0,
            "sequence_start": 0,
            "sequence_end": 1,
            "status": "recognized",
            "gloss_id": "MOCK_GREETING",
            "model_version": "mock-0",
            "is_mock": True,
        }
    )

    async def repeated_prediction(self, frame, *, connection_id):
        # Only frames 1 and 3 yield the identical prediction/window id.
        if frame.sequence in (1, 3):
            return InferenceOutcome(repeated, "ok")
        return InferenceOutcome(None, "window_not_ready")

    monkeypatch.setattr(InferenceService, "process_frame", repeated_prediction)

    with make_client(**mock_inference_settings(registry_path)) as client:
        with connect(client) as websocket:
            for sequence in range(5):
                websocket.send_json(frame_factory(sequence=sequence).model_dump())
                ack = websocket.receive_json()
                assert ack["type"] == "frame_ack"
                if sequence in (1, 3):
                    assert websocket.receive_json()["type"] == "sign_prediction"
                if sequence == 1:
                    caption = websocket.receive_json()
                    assert caption["type"] == "caption_update"
                    assert caption["window_id"] == 0
            # If the repeated prediction had emitted a second caption, this read
            # would have returned it instead of the next acknowledgement.
            websocket.send_json(frame_factory(sequence=5).model_dump())
            assert websocket.receive_json()["type"] == "frame_ack"
