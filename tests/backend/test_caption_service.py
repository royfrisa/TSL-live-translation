"""Caption service: registry lookup, statuses, and prediction association."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.prediction import SignPredictionEvent
from app.services.caption_service import CaptionService
from app.services.gloss_registry import GlossRegistry


@pytest.fixture
def service(test_registry_path: Path) -> CaptionService:
    return CaptionService(GlossRegistry.load(test_registry_path))


def prediction(**overrides: Any) -> SignPredictionEvent:
    data: dict[str, Any] = {
        "stream_id": "stream-demo-0001",
        "window_id": 4,
        "sequence_start": 40,
        "sequence_end": 55,
        "status": "recognized",
        "gloss_id": "SYNTH_GREETING",
        "confidence": 0.7,
        "model_version": "mock-0",
        "latency_ms": 9.5,
        "is_mock": True,
    }
    data.update(overrides)
    return SignPredictionEvent.model_validate(data)


def test_approved_entry_produces_bilingual_caption(service: CaptionService) -> None:
    update = service.caption_for(prediction(), prediction_timestamp_ms=1766300000000)

    assert update is not None
    assert update.caption_status == "caption_ready"
    assert update.thai_caption == "[ทดสอบ] ทักทาย"
    assert update.english_caption == "[TEST] greeting"
    assert update.usage_note == "Synthetic note for tests only."
    # Association with the original prediction.
    assert update.stream_id == "stream-demo-0001"
    assert update.window_id == 4
    assert update.gloss_id == "SYNTH_GREETING"
    assert update.model_version == "mock-0"
    assert update.confidence == 0.7
    assert update.prediction_timestamp_ms == 1766300000000
    assert update.is_mock is True


def test_unknown_gloss_is_explicit(service: CaptionService) -> None:
    update = service.caption_for(prediction(gloss_id="NOT_IN_REGISTRY"))

    assert update is not None
    assert update.caption_status == "unknown_gloss"
    assert update.thai_caption is None
    assert update.english_caption is None
    assert update.gloss_id == "NOT_IN_REGISTRY"


@pytest.mark.parametrize("gloss_id", ["SYNTH_DRAFT", "SYNTH_PENDING", "SYNTH_NO_REVIEW"])
def test_unreviewed_entries_require_review(service: CaptionService, gloss_id: str) -> None:
    update = service.caption_for(prediction(gloss_id=gloss_id))

    assert update is not None
    assert update.caption_status == "review_required"
    assert update.thai_caption is None
    assert update.english_caption is None


@pytest.mark.parametrize(
    "gloss_id", ["SYNTH_DEPRECATED", "SYNTH_MISSING_THAI", "SYNTH_MISSING_ENGLISH", "SYNTH_REJECTED"]
)
def test_unavailable_translations_are_not_displayed(
    service: CaptionService, gloss_id: str
) -> None:
    update = service.caption_for(prediction(gloss_id=gloss_id))

    assert update is not None
    assert update.caption_status == "translation_unavailable"
    assert update.thai_caption is None
    assert update.english_caption is None


def test_uncertain_predictions_can_be_captioned_but_stay_unverified(
    service: CaptionService,
) -> None:
    update = service.caption_for(prediction(status="uncertain", confidence=0.2))

    # The caption is the reviewed gloss text; confidence remains uncalibrated.
    assert update is not None
    assert update.caption_status == "caption_ready"
    assert update.confidence == 0.2


@pytest.mark.parametrize(
    "status", ["no_sign_detected", "model_not_configured", "invalid_input"]
)
def test_non_recognition_predictions_produce_no_caption(
    service: CaptionService, status: str
) -> None:
    assert service.caption_for(prediction(status=status, gloss_id=None)) is None


def test_no_registry_produces_no_caption() -> None:
    service = CaptionService(None, detail="registry_load_failed")

    assert service.caption_for(prediction()) is None

    status = service.status()
    assert status.registry_loaded is False
    assert status.detail == "registry_load_failed"
    assert status.entry_count == 0


def test_status_reports_registry_versions(service: CaptionService) -> None:
    status = service.status()

    assert status.registry_loaded is True
    assert status.vocabulary_version == "0.0.1-test"
    assert status.entry_count == 10
    assert status.approved_entry_count == 5
    assert status.phrase_mapping_count == 2


def test_malformed_prediction_is_rejected(service: CaptionService) -> None:
    with pytest.raises(ValidationError):
        SignPredictionEvent.model_validate(
            {"stream_id": "s", "window_id": -1, "status": "recognized"}
        )
