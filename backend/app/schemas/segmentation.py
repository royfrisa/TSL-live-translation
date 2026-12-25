"""Versioned segmentation annotation schema.

Annotation sets live outside the gloss registry and contain no raw video, audio,
landmarks, face data, or direct identifiers. ``sequence_id`` and ``signer_id``
are pseudonymous references whose mapping to raw media is kept in a separate
access-controlled store.

Ambiguity is represented explicitly: unknown glosses use ``unknown_gloss=true``
with ``gloss_id=null``; boundary uncertainty uses ``boundary_uncertainty``;
overlapping/simultaneous signs share an ``overlap_group``. Semantic checks
(ordering, overlap rules, gloss references, review approval) live in
``app.services.segmentation_validation``.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.landmark_stream import StrictModel

SEGMENTATION_ANNOTATION_SCHEMA_VERSION = "1.0"

AnnotationId = Annotated[str, Field(min_length=1, max_length=64)]
GlossId = Annotated[str, Field(min_length=1, max_length=64)]


def _validate_identifier(value: str | None, *, label: str) -> str | None:
    if value is None:
        return None
    if not value or value.strip() != value or any(
        ord(char) < 32 or ord(char) == 127 for char in value
    ):
        raise ValueError(
            f"{label} must be non-empty without control characters or surrounding whitespace"
        )
    return value


class BoundaryUncertainty(StrictModel):
    """Explicit boundary uncertainty; never automatically resolved."""

    start: bool = False
    end: bool = False
    note: str | None = Field(default=None, max_length=500)


class SegmentationSegment(StrictModel):
    """One annotated sign segment (frame range and timestamps)."""

    segment_id: AnnotationId
    gloss_id: GlossId | None = None
    unknown_gloss: bool = False
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    start_frame: int = Field(ge=0)
    end_frame: int = Field(ge=0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    boundary_uncertainty: BoundaryUncertainty = Field(default_factory=BoundaryUncertainty)
    overlap_group: AnnotationId | None = None
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("segment_id")
    @classmethod
    def _valid_segment_id(cls, value: str) -> str:
        validated = _validate_identifier(value, label="segment_id")
        assert validated is not None
        return validated

    @field_validator("gloss_id", "overlap_group")
    @classmethod
    def _valid_optional_ids(cls, value: str | None) -> str | None:
        return _validate_identifier(value, label="segment identifier")

    @model_validator(mode="after")
    def _validate_ranges_and_gloss(self) -> "SegmentationSegment":
        if self.end_ms <= self.start_ms:
            raise ValueError("end_ms must be greater than start_ms")
        if self.end_frame < self.start_frame:
            raise ValueError("end_frame must be greater than or equal to start_frame")
        if self.unknown_gloss and self.gloss_id is not None:
            raise ValueError("unknown_gloss=true requires gloss_id=null")
        if not self.unknown_gloss and self.gloss_id is None:
            raise ValueError("gloss_id is required unless unknown_gloss=true")
        return self


class SegmentationAnnotationSet(StrictModel):
    """One annotator's versioned annotation for a pseudonymous sequence."""

    schema_version: Literal["1.0"]
    annotation_set_id: AnnotationId
    sequence_id: AnnotationId
    signer_id: AnnotationId
    annotator_id: AnnotationId
    annotator_role: Literal["annotator", "tsl_reviewer"]
    created_at: str = Field(min_length=1, max_length=32)
    sequence_start_ms: int | None = Field(default=None, ge=0)
    sequence_end_ms: int | None = Field(default=None, ge=0)
    sequence_start_frame: int | None = Field(default=None, ge=0)
    sequence_end_frame: int | None = Field(default=None, ge=0)
    review_status: Literal[
        "unreviewed", "in_review", "approved", "rejected", "needs_revision"
    ]
    reviewer_id: AnnotationId | None = None
    reviewer_role: Literal["tsl_reviewer", "approver"] | None = None
    reviewed_at: str | None = Field(default=None, max_length=32)
    review_notes: str | None = Field(default=None, max_length=2000)
    segments: list[SegmentationSegment] = Field(min_length=1, max_length=1000)

    @field_validator(
        "annotation_set_id", "sequence_id", "signer_id", "annotator_id", "reviewer_id"
    )
    @classmethod
    def _valid_ids(cls, value: str | None) -> str | None:
        return _validate_identifier(value, label="identifier")

    @model_validator(mode="after")
    def _validate_set(self) -> "SegmentationAnnotationSet":
        ms_pair = (self.sequence_start_ms is not None, self.sequence_end_ms is not None)
        if ms_pair[0] != ms_pair[1]:
            raise ValueError("sequence_start_ms and sequence_end_ms must be set together")
        if (
            self.sequence_start_ms is not None
            and self.sequence_end_ms is not None
            and self.sequence_end_ms <= self.sequence_start_ms
        ):
            raise ValueError("sequence_end_ms must be greater than sequence_start_ms")

        frame_pair = (
            self.sequence_start_frame is not None,
            self.sequence_end_frame is not None,
        )
        if frame_pair[0] != frame_pair[1]:
            raise ValueError(
                "sequence_start_frame and sequence_end_frame must be set together"
            )
        if (
            self.sequence_start_frame is not None
            and self.sequence_end_frame is not None
            and self.sequence_end_frame <= self.sequence_start_frame
        ):
            raise ValueError(
                "sequence_end_frame must be greater than sequence_start_frame"
            )

        reviewer_fields = (self.reviewer_id, self.reviewer_role, self.reviewed_at)
        if any(field is not None for field in reviewer_fields) and not all(
            field is not None for field in reviewer_fields
        ):
            raise ValueError(
                "reviewer_id, reviewer_role and reviewed_at must be provided together"
            )
        if self.review_status in {"approved", "rejected", "needs_revision"} and not all(
            field is not None for field in reviewer_fields
        ):
            raise ValueError(
                f"reviewer identity, role and date are required for review_status="
                f"{self.review_status}"
            )
        return self
