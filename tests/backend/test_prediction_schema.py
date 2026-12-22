"""Prediction event schema and protocol-level validation tests."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.ml.prediction_validator import (
    PredictionValidationError,
    validate_gloss_id,
    validate_prediction_payload,
)
from app.schemas.prediction import ModelStatusResponse, SignPredictionEvent


def event_dict(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "stream_id": "stream-demo-0001",
        "window_id": 0,
        "sequence_start": 0,
        "sequence_end": 15,
        "status": "recognized",
        "gloss_id": "G01",
        "confidence": 0.8,
        "model_version": "20260101",
        "latency_ms": 12.5,
    }
    data.update(overrides)
    return data


def test_valid_recognized_event() -> None:
    event = SignPredictionEvent.model_validate(event_dict())

    assert event.type == "sign_prediction"
    assert event.schema_version == "1.0"
    assert event.is_mock is False


def test_uncertain_event_may_carry_gloss_and_confidence() -> None:
    event = SignPredictionEvent.model_validate(event_dict(status="uncertain", confidence=0.2))

    assert event.status == "uncertain"
    assert event.gloss_id == "G01"


@pytest.mark.parametrize(
    "overrides",
    [
        {"status": "recognized", "gloss_id": None},
        {"status": "uncertain", "gloss_id": None},
        {"status": "no_sign_detected", "gloss_id": "G01"},
        {"status": "model_not_configured", "gloss_id": "G01"},
        {"status": "made_up", "gloss_id": "G01"},
        {"confidence": 1.5},
        {"confidence": -0.1},
        {"latency_ms": -1},
        {"sequence_start": 5, "sequence_end": 4},
    ],
)
def test_invalid_events_are_rejected(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        SignPredictionEvent.model_validate(event_dict(**overrides))


def test_no_sign_event_without_gloss() -> None:
    event = SignPredictionEvent.model_validate(
        event_dict(status="no_sign_detected", gloss_id=None, confidence=None)
    )

    assert event.gloss_id is None


def test_translation_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        SignPredictionEvent.model_validate(event_dict(thai_caption="สวัสดี"))


def test_validate_prediction_payload_accepts_valid_events() -> None:
    event = validate_prediction_payload(event_dict())

    assert isinstance(event, SignPredictionEvent)


def test_validate_prediction_payload_rejects_translation_fields() -> None:
    with pytest.raises(PredictionValidationError, match="translation"):
        validate_prediction_payload(event_dict(english_caption="Hello"))


def test_validate_prediction_payload_rejects_confidence_without_recognition() -> None:
    with pytest.raises(PredictionValidationError, match="confidence"):
        validate_prediction_payload(
            event_dict(status="no_sign_detected", gloss_id=None, confidence=0.5)
        )


def test_validate_prediction_payload_rejects_invalid_event() -> None:
    with pytest.raises(PredictionValidationError):
        validate_prediction_payload({"type": "sign_prediction"})


def test_validate_gloss_id_against_vocabulary() -> None:
    assert validate_gloss_id("G01", {"G01", "G02"}) == "G01"

    with pytest.raises(PredictionValidationError, match="vocabulary"):
        validate_gloss_id("G99", {"G01"})
    with pytest.raises(PredictionValidationError, match="non-empty"):
        validate_gloss_id("  ", None)


def test_model_status_defaults() -> None:
    status = ModelStatusResponse(provider="none", status="not_configured")

    assert status.model_id is None
    assert status.is_mock is False
