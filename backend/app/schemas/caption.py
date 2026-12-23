"""Bilingual caption event schema.

A ``caption_update`` is derived from one ``sign_prediction`` event and carries
only reviewed registry text. It is never a sentence translation and never
replaces the prediction or the frame acknowledgement.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from app.schemas.landmark_stream import StrictModel

CaptionStatus = Literal[
    "caption_ready",
    "unknown_gloss",
    "translation_unavailable",
    "review_required",
]


class CaptionUpdate(StrictModel):
    """Server -> client: reviewed bilingual display mapping for a prediction."""

    schema_version: Literal["1.0"] = "1.0"
    type: Literal["caption_update"] = "caption_update"
    stream_id: str
    window_id: int = Field(ge=0)
    gloss_id: str | None = Field(default=None, max_length=64)
    thai_caption: str | None = None
    english_caption: str | None = None
    caption_status: CaptionStatus
    vocabulary_version: str = Field(min_length=1, max_length=32)
    model_version: str | None = Field(default=None, max_length=64)
    # Classifier score copied from the prediction: uncalibrated, not a
    # probability of correctness.
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    prediction_timestamp_ms: int | None = Field(default=None, ge=0)
    is_mock: bool = False
    # Contextual note from the registry reviewer; not a caption.
    usage_note: str | None = None

    @model_validator(mode="after")
    def _consistent_status(self) -> "CaptionUpdate":
        if self.caption_status == "caption_ready":
            if not self.gloss_id or not self.thai_caption or not self.english_caption:
                raise ValueError("caption_ready requires a gloss and both captions")
        elif self.thai_caption is not None or self.english_caption is not None:
            raise ValueError("only caption_ready may include caption text")
        return self


class CaptionStatusResponse(StrictModel):
    """Readiness of the gloss registry (no vocabulary contents)."""

    registry_loaded: bool
    vocabulary_version: str | None = None
    entry_count: int = Field(ge=0)
    approved_entry_count: int = Field(ge=0)
    detail: str | None = None
