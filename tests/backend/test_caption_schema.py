"""Caption event schema tests."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.caption import CaptionStatusResponse, CaptionUpdate


def caption_dict(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "stream_id": "stream-demo-0001",
        "window_id": 1,
        "gloss_id": "G01",
        "thai_caption": "ทดสอบ",
        "english_caption": "Test",
        "caption_status": "caption_ready",
        "vocabulary_version": "0.0.1-test",
        "model_version": "mock-0",
        "confidence": 0.5,
        "prediction_timestamp_ms": 1000,
    }
    data.update(overrides)
    return data


def test_valid_caption_event() -> None:
    update = CaptionUpdate.model_validate(caption_dict())

    assert update.type == "caption_update"
    assert update.schema_version == "1.0"
    assert update.is_mock is False


@pytest.mark.parametrize(
    "overrides",
    [
        {"thai_caption": None},
        {"english_caption": None},
        {"gloss_id": None},
        {"caption_status": "unknown_gloss"},
        {"caption_status": "made_up"},
        {"confidence": 1.5},
        {"window_id": -1},
        {"prediction_timestamp_ms": -1},
        {"extra": "field"},
    ],
)
def test_invalid_caption_events_are_rejected(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        CaptionUpdate.model_validate(caption_dict(**overrides))


@pytest.mark.parametrize(
    "status", ["unknown_gloss", "translation_unavailable", "review_required"]
)
def test_non_ready_statuses_must_not_carry_caption_text(status: str) -> None:
    with pytest.raises(ValidationError, match="only caption_ready"):
        CaptionUpdate.model_validate(
            caption_dict(caption_status=status, thai_caption="ทดสอบ", english_caption="Test")
        )

    update = CaptionUpdate.model_validate(
        caption_dict(
            caption_status=status,
            thai_caption=None,
            english_caption=None,
        )
    )
    assert update.gloss_id == "G01"


def test_non_ready_status_may_omit_gloss() -> None:
    update = CaptionUpdate.model_validate(
        caption_dict(caption_status="unknown_gloss", gloss_id=None, thai_caption=None, english_caption=None)
    )

    assert update.gloss_id is None


def test_caption_status_defaults() -> None:
    status = CaptionStatusResponse(registry_loaded=False, entry_count=0, approved_entry_count=0)

    assert status.vocabulary_version is None
    assert status.detail is None
