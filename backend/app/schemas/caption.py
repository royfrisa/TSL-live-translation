"""Bilingual caption event schema.

A ``caption_update`` is derived from one ``sign_prediction`` event and carries
only reviewed, fully published registry text. It is never a sentence
translation and never replaces the prediction or the frame acknowledgement.
Sequence-level production captions require an exact published phrase mapping
with approved segmentation evidence and an explicit default-off policy;
``partial_translation`` remains valid in the wire contract for backward
compatibility but is not emitted from per-gloss concatenation.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.landmark_stream import StrictModel

CaptionStatus = Literal[
    "caption_ready",
    "partial_translation",
    "unknown_gloss",
    "translation_unavailable",
    "review_required",
]


class CaptionUpdate(StrictModel):
    """Server -> client: reviewed bilingual display mapping for a prediction.

    ``caption_ready`` is a complete mapping for a single published gloss or an
    exact published phrase mapping with approved evidence and explicitly enabled
    sequence policy. ``partial_translation`` is retained in the wire schema for
    backward compatibility only (legacy events) and must never be presented as
    a complete translation. All other statuses carry no caption text.
    """

    schema_version: Literal["1.0"] = "1.0"
    type: Literal["caption_update"] = "caption_update"
    stream_id: str
    window_id: int = Field(ge=0)
    gloss_id: str | None = Field(default=None, min_length=1, max_length=64)
    gloss_sequence: list[str] | None = Field(default=None, max_length=32)
    thai_caption: str | None = Field(default=None, min_length=1)
    english_caption: str | None = Field(default=None, min_length=1)
    caption_status: CaptionStatus
    vocabulary_version: str = Field(min_length=1, max_length=32)
    model_version: str | None = Field(default=None, max_length=64)
    # Classifier score copied from the prediction: uncalibrated, not a
    # probability of correctness.
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    prediction_timestamp_ms: int | None = Field(default=None, ge=0)
    sequence_start: int | None = Field(default=None, ge=0)
    sequence_end: int | None = Field(default=None, ge=0)
    is_mock: bool = False
    # Contextual note from the registry reviewer; not a caption.
    usage_note: str | None = None

    @field_validator("gloss_sequence")
    @classmethod
    def _valid_gloss_sequence(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        if not value:
            raise ValueError("gloss_sequence must not be empty")
        for gloss in value:
            if not gloss or len(gloss) > 64:
                raise ValueError("gloss_sequence entries must be 1..64 characters")
            if gloss.strip() != gloss or any(ord(c) < 32 or ord(c) == 127 for c in gloss):
                raise ValueError("gloss_sequence entries must not contain control characters")
        return value

    @model_validator(mode="after")
    def _consistent_status(self) -> "CaptionUpdate":
        if self.sequence_start is not None and self.sequence_end is not None:
            if self.sequence_end < self.sequence_start:
                raise ValueError("sequence_end must be >= sequence_start")

        has_gloss = bool(self.gloss_id) or bool(self.gloss_sequence)
        if self.caption_status == "caption_ready":
            if not has_gloss or not self.thai_caption or not self.english_caption:
                raise ValueError("caption_ready requires a gloss and both captions")
        elif self.caption_status == "partial_translation":
            if not has_gloss or (not self.thai_caption and not self.english_caption):
                raise ValueError(
                    "partial_translation requires a gloss and at least one caption"
                )
        elif self.thai_caption is not None or self.english_caption is not None:
            raise ValueError("only caption_ready or partial_translation may include caption text")
        return self


class CaptionStatusResponse(StrictModel):
    """Readiness of the gloss registry (no vocabulary contents)."""

    registry_loaded: bool
    vocabulary_version: str | None = None
    entry_count: int = Field(ge=0)
    approved_entry_count: int = Field(ge=0)
    phrase_mapping_count: int = Field(default=0, ge=0)
    detail: str | None = None
