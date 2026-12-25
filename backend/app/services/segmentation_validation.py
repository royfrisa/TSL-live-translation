"""Semantic validation for versioned segmentation annotation sets.

This stage checks structure beyond Pydantic field types: duplicate segment IDs,
ordering, timestamp/frame consistency, declared sequence bounds, overlaps and
simultaneity groups, gloss references, explicit unknown segments, uncertain
boundaries, schema version, and review approval. Ambiguities are reported and
preserved; the validator never rewrites annotations or resolves boundaries.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.schemas.segmentation import (
    SEGMENTATION_ANNOTATION_SCHEMA_VERSION,
    SegmentationAnnotationSet,
    SegmentationSegment,
)
from app.services.gloss_registry import GlossRegistry


class SegmentationValidationError(RuntimeError):
    """The annotation set is unreadable or fails schema validation."""


@dataclass(frozen=True)
class SegmentationValidationReport:
    annotation_set: SegmentationAnnotationSet
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    review_approved: bool
    unknown_segment_ids: tuple[str, ...]
    uncertain_boundary_segment_ids: tuple[str, ...]
    overlap_segment_ids: tuple[str, ...]

    @property
    def valid(self) -> bool:
        return not self.errors

    def require_valid(self) -> "SegmentationValidationReport":
        if self.errors:
            raise SegmentationValidationError("; ".join(self.errors))
        return self


def _segments_overlap_time(a: SegmentationSegment, b: SegmentationSegment) -> bool:
    return a.start_ms < b.end_ms and b.start_ms < a.end_ms


def _segments_overlap_frames(a: SegmentationSegment, b: SegmentationSegment) -> bool:
    # Frame ranges are inclusive on both ends.
    return a.start_frame <= b.end_frame and b.start_frame <= a.end_frame


class SegmentationValidator:
    """Validate segmentation annotation sets without auto-resolving ambiguity."""

    @classmethod
    def validate(
        cls,
        annotation_set: SegmentationAnnotationSet,
        *,
        registry: GlossRegistry | None = None,
        require_review_approved: bool = False,
    ) -> SegmentationValidationReport:
        errors: list[str] = []
        warnings: list[str] = []
        unknown_segment_ids: list[str] = []
        uncertain_segment_ids: list[str] = []
        overlap_segment_ids: list[str] = []

        if annotation_set.schema_version != SEGMENTATION_ANNOTATION_SCHEMA_VERSION:
            errors.append(f"unsupported_schema_version:{annotation_set.schema_version}")

        review_approved = annotation_set.review_status == "approved"
        if review_approved and (
            not annotation_set.reviewer_id or not annotation_set.reviewed_at
        ):
            errors.append("approved_annotation_set_missing_reviewer_record")
        if require_review_approved and not review_approved:
            errors.append(
                f"annotation_set_review_not_approved:{annotation_set.review_status}"
            )

        seen_segment_ids: set[str] = set()
        previous_start_ms: int | None = None
        previous_segment_id: str | None = None
        for segment in annotation_set.segments:
            if segment.segment_id in seen_segment_ids:
                errors.append(f"duplicate_segment_id:{segment.segment_id}")
            seen_segment_ids.add(segment.segment_id)

            if previous_start_ms is not None and segment.start_ms < previous_start_ms:
                errors.append(
                    f"segments_out_of_order:{previous_segment_id}:{segment.segment_id}"
                )
            previous_start_ms = segment.start_ms
            previous_segment_id = segment.segment_id

            if (
                annotation_set.sequence_start_ms is not None
                and annotation_set.sequence_end_ms is not None
                and (
                    segment.start_ms < annotation_set.sequence_start_ms
                    or segment.end_ms > annotation_set.sequence_end_ms
                )
            ):
                errors.append(
                    f"segment_outside_sequence_time_bounds:{segment.segment_id}"
                )
            if (
                annotation_set.sequence_start_frame is not None
                and annotation_set.sequence_end_frame is not None
                and (
                    segment.start_frame < annotation_set.sequence_start_frame
                    or segment.end_frame > annotation_set.sequence_end_frame
                )
            ):
                errors.append(
                    f"segment_outside_sequence_frame_bounds:{segment.segment_id}"
                )

            if segment.unknown_gloss:
                unknown_segment_ids.append(segment.segment_id)
                warnings.append(f"explicit_unknown_gloss:{segment.segment_id}")
            elif (
                segment.gloss_id is not None
                and registry is not None
                and registry.get(segment.gloss_id) is None
            ):
                errors.append(
                    f"unknown_gloss_reference:{segment.segment_id}:{segment.gloss_id}"
                )

            if segment.boundary_uncertainty.start or segment.boundary_uncertainty.end:
                uncertain_segment_ids.append(segment.segment_id)
                warnings.append(f"uncertain_boundary:{segment.segment_id}")

        segments = annotation_set.segments
        for index, first in enumerate(segments):
            for second in segments[index + 1 :]:
                if (
                    first.start_ms < second.start_ms
                    and first.start_frame > second.start_frame
                ) or (
                    first.start_ms > second.start_ms
                    and first.start_frame < second.start_frame
                ):
                    errors.append(
                        "inconsistent_frame_time_order:"
                        f"{first.segment_id}:{second.segment_id}"
                    )

                time_overlap = _segments_overlap_time(first, second)
                frame_overlap = _segments_overlap_frames(first, second)
                if time_overlap != frame_overlap:
                    errors.append(
                        "inconsistent_overlap_time_frame:"
                        f"{first.segment_id}:{second.segment_id}"
                    )
                    continue
                if not time_overlap:
                    continue
                if (
                    first.overlap_group is not None
                    and first.overlap_group == second.overlap_group
                ):
                    for segment_id in (first.segment_id, second.segment_id):
                        if segment_id not in overlap_segment_ids:
                            overlap_segment_ids.append(segment_id)
                else:
                    errors.append(
                        f"unmarked_overlap:{first.segment_id}:{second.segment_id}"
                    )

        return SegmentationValidationReport(
            annotation_set=annotation_set,
            errors=tuple(errors),
            warnings=tuple(warnings),
            review_approved=review_approved,
            unknown_segment_ids=tuple(unknown_segment_ids),
            uncertain_boundary_segment_ids=tuple(uncertain_segment_ids),
            overlap_segment_ids=tuple(overlap_segment_ids),
        )

    @classmethod
    def validate_raw(
        cls,
        raw: Mapping[str, Any],
        *,
        registry: GlossRegistry | None = None,
        require_review_approved: bool = False,
    ) -> SegmentationValidationReport:
        if not isinstance(raw, Mapping):
            raise SegmentationValidationError("annotation set must be a JSON object")
        try:
            annotation_set = SegmentationAnnotationSet.model_validate(dict(raw))
        except ValidationError as exc:
            raise SegmentationValidationError(
                "segmentation annotation failed schema validation"
            ) from exc
        return cls.validate(
            annotation_set,
            registry=registry,
            require_review_approved=require_review_approved,
        )

    @classmethod
    def load(
        cls,
        path: Path,
        *,
        registry: GlossRegistry | None = None,
        require_review_approved: bool = False,
    ) -> SegmentationValidationReport:
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise SegmentationValidationError(
                f"segmentation annotation could not be read: {path}"
            ) from exc
        return cls.validate_raw(
            raw,
            registry=registry,
            require_review_approved=require_review_approved,
        )
