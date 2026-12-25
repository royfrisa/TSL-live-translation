"""Segmentation annotation validation tests (synthetic data only).

These tests exercise schema and semantic validation. They do not represent real
TSL annotation, segmentation accuracy, or reviewer approval.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.schemas.segmentation import (
    BoundaryUncertainty,
    SegmentationAnnotationSet,
    SegmentationSegment,
)
from app.services.gloss_registry import GlossRegistry
from app.services.segmentation_validation import (
    SegmentationValidationError,
    SegmentationValidator,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def segment(
    segment_id: str = "SEG1",
    gloss_id: str | None = "SYNTH_GREETING",
    **overrides: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "segment_id": segment_id,
        "gloss_id": gloss_id,
        "unknown_gloss": gloss_id is None,
        "start_ms": 0,
        "end_ms": 500,
        "start_frame": 0,
        "end_frame": 15,
        "confidence": 0.9,
        "boundary_uncertainty": {"start": False, "end": False, "note": None},
        "overlap_group": None,
        "note": None,
    }
    data.update(overrides)
    return data


def annotation_set(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema_version": "1.0",
        "annotation_set_id": "SYNTH_ANN_SET_1",
        "sequence_id": "SYNTH_SEQ_1",
        "signer_id": "SYNTH_SIGNER_1",
        "annotator_id": "SYNTH_ANNOTATOR_1",
        "annotator_role": "annotator",
        "created_at": "2026-01-01",
        "sequence_start_ms": 0,
        "sequence_end_ms": 3000,
        "sequence_start_frame": 0,
        "sequence_end_frame": 90,
        "review_status": "approved",
        "reviewer_id": "SYNTH_TSL_REVIEWER",
        "reviewer_role": "tsl_reviewer",
        "reviewed_at": "2026-01-02",
        "review_notes": None,
        "segments": [
            segment("SEG1", "SYNTH_GREETING", start_ms=0, end_ms=500, start_frame=0, end_frame=15),
            segment(
                "SEG2",
                "SYNTH_PHRASE_FIRST",
                start_ms=600,
                end_ms=1100,
                start_frame=18,
                end_frame=33,
            ),
        ],
    }
    data.update(overrides)
    return data


def test_valid_annotation_set_passes_with_review_approval(
    test_registry_path: Path,
) -> None:
    registry = GlossRegistry.load(test_registry_path)

    report = SegmentationValidator.validate_raw(
        annotation_set(),
        registry=registry,
        require_review_approved=True,
    )

    assert report.valid is True
    assert report.errors == ()
    assert report.review_approved is True
    assert report.unknown_segment_ids == ()
    assert report.uncertain_boundary_segment_ids == ()
    assert report.overlap_segment_ids == ()


def test_unknown_segment_and_uncertain_boundary_are_preserved_not_resolved(
    test_registry_path: Path,
) -> None:
    registry = GlossRegistry.load(test_registry_path)
    document = annotation_set(
        segments=[
            segment(
                "SEG1",
                None,
                start_ms=0,
                end_ms=500,
                start_frame=0,
                end_frame=15,
                boundary_uncertainty={
                    "start": True,
                    "end": False,
                    "note": "Synthetic uncertain onset",
                },
            ),
            segment(
                "SEG2",
                "SYNTH_GREETING",
                start_ms=600,
                end_ms=1100,
                start_frame=18,
                end_frame=33,
            ),
        ]
    )

    report = SegmentationValidator.validate_raw(document, registry=registry)

    assert report.valid is True
    assert report.unknown_segment_ids == ("SEG1",)
    assert report.uncertain_boundary_segment_ids == ("SEG1",)
    assert "explicit_unknown_gloss:SEG1" in report.warnings
    assert "uncertain_boundary:SEG1" in report.warnings
    preserved = report.annotation_set.segments[0]
    assert preserved.gloss_id is None
    assert preserved.unknown_gloss is True
    assert preserved.boundary_uncertainty == BoundaryUncertainty(
        start=True, end=False, note="Synthetic uncertain onset"
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"end_ms": 0},
        {"end_ms": 100, "start_ms": 500},
        {"start_frame": 10, "end_frame": 9},
        {"start_ms": -1},
        {"start_frame": -1},
    ],
)
def test_invalid_timestamp_or_frame_ranges_are_rejected(overrides: dict[str, Any]) -> None:
    document = annotation_set(segments=[segment("SEG1", **overrides)])

    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.validate_raw(document)


def test_invalid_sequence_bounds_and_version_are_rejected() -> None:
    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.validate_raw(
            annotation_set(sequence_start_ms=1000, sequence_end_ms=500)
        )
    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.validate_raw(
            annotation_set(sequence_start_frame=10, sequence_end_frame=5)
        )
    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.validate_raw(annotation_set(schema_version="2.0"))


def test_segment_outside_sequence_bounds_is_reported() -> None:
    document = annotation_set(
        sequence_start_ms=0,
        sequence_end_ms=400,
        sequence_start_frame=0,
        sequence_end_frame=12,
    )

    report = SegmentationValidator.validate_raw(document)

    assert report.valid is False
    assert "segment_outside_sequence_time_bounds:SEG1" in report.errors
    assert "segment_outside_sequence_frame_bounds:SEG1" in report.errors


def test_duplicate_segment_ids_are_reported() -> None:
    document = annotation_set(
        segments=[
            segment("SEG1", start_ms=0, end_ms=500, start_frame=0, end_frame=15),
            segment("SEG1", start_ms=600, end_ms=1100, start_frame=18, end_frame=33),
        ]
    )

    report = SegmentationValidator.validate_raw(document)

    assert report.valid is False
    assert "duplicate_segment_id:SEG1" in report.errors


def test_unknown_gloss_reference_is_reported_when_registry_supplied(
    test_registry_path: Path,
) -> None:
    registry = GlossRegistry.load(test_registry_path)
    document = annotation_set(
        segments=[segment("SEG1", "NOT_IN_REGISTRY")]
    )

    report = SegmentationValidator.validate_raw(document, registry=registry)

    assert report.valid is False
    assert "unknown_gloss_reference:SEG1:NOT_IN_REGISTRY" in report.errors


def test_explicit_unknown_gloss_is_valid_without_registry_reference() -> None:
    document = annotation_set(segments=[segment("SEG1", None)])

    report = SegmentationValidator.validate_raw(document)

    assert report.valid is True
    assert report.unknown_segment_ids == ("SEG1",)


def test_gloss_must_be_explicitly_known_or_unknown() -> None:
    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.validate_raw(
            annotation_set(segments=[segment("SEG1", None, unknown_gloss=False)])
        )
    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.validate_raw(
            annotation_set(
                segments=[segment("SEG1", "SYNTH_GREETING", unknown_gloss=True)]
            )
        )


def test_unmarked_overlap_is_rejected_and_marked_simultaneity_is_recorded() -> None:
    overlapping = [
        segment("SEG1", start_ms=0, end_ms=600, start_frame=0, end_frame=18),
        segment(
            "SEG2",
            "SYNTH_PHRASE_FIRST",
            start_ms=300,
            end_ms=900,
            start_frame=9,
            end_frame=27,
        ),
    ]

    unmarked = SegmentationValidator.validate_raw(annotation_set(segments=overlapping))
    assert unmarked.valid is False
    assert "unmarked_overlap:SEG1:SEG2" in unmarked.errors

    marked = SegmentationValidator.validate_raw(
        annotation_set(
            segments=[
                {**overlapping[0], "overlap_group": "SYNTH_SIMULTANEOUS_1"},
                {**overlapping[1], "overlap_group": "SYNTH_SIMULTANEOUS_1"},
            ]
        )
    )
    assert marked.valid is True
    assert marked.overlap_segment_ids == ("SEG1", "SEG2")


def test_inconsistent_time_and_frame_overlap_is_reported() -> None:
    document = annotation_set(
        segments=[
            segment("SEG1", start_ms=0, end_ms=600, start_frame=0, end_frame=5),
            segment(
                "SEG2",
                "SYNTH_PHRASE_FIRST",
                start_ms=300,
                end_ms=900,
                start_frame=20,
                end_frame=30,
                overlap_group="SYNTH_SIMULTANEOUS_1",
            ),
        ]
    )
    document["segments"][0]["overlap_group"] = "SYNTH_SIMULTANEOUS_1"

    report = SegmentationValidator.validate_raw(document)

    assert report.valid is False
    assert "inconsistent_overlap_time_frame:SEG1:SEG2" in report.errors


def test_segment_ordering_and_frame_time_consistency_are_checked() -> None:
    out_of_order = annotation_set(
        segments=[
            segment("SEG1", start_ms=600, end_ms=1000, start_frame=18, end_frame=30),
            segment(
                "SEG2",
                "SYNTH_PHRASE_FIRST",
                start_ms=0,
                end_ms=400,
                start_frame=0,
                end_frame=12,
            ),
        ]
    )
    ordering_report = SegmentationValidator.validate_raw(out_of_order)
    assert ordering_report.valid is False
    assert "segments_out_of_order:SEG1:SEG2" in ordering_report.errors

    inconsistent = annotation_set(
        segments=[
            segment("SEG1", start_ms=0, end_ms=500, start_frame=20, end_frame=35),
            segment(
                "SEG2",
                "SYNTH_PHRASE_FIRST",
                start_ms=600,
                end_ms=1100,
                start_frame=0,
                end_frame=15,
            ),
        ]
    )
    consistency_report = SegmentationValidator.validate_raw(inconsistent)
    assert consistency_report.valid is False
    assert "inconsistent_frame_time_order:SEG1:SEG2" in consistency_report.errors


def test_missing_review_status_is_rejected() -> None:
    document = annotation_set()
    del document["review_status"]

    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.validate_raw(document)


def test_review_approval_requires_reviewer_record_and_can_be_enforced() -> None:
    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.validate_raw(
            annotation_set(
                review_status="approved",
                reviewer_id=None,
                reviewer_role=None,
                reviewed_at=None,
            )
        )
    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.validate_raw(
            annotation_set(reviewer_id=None, reviewer_role=None, reviewed_at=None)
        )

    in_review = annotation_set(
        review_status="in_review",
        reviewer_id=None,
        reviewer_role=None,
        reviewed_at=None,
    )
    report = SegmentationValidator.validate_raw(in_review)
    assert report.valid is True
    assert report.review_approved is False

    strict_report = SegmentationValidator.validate_raw(
        in_review, require_review_approved=True
    )
    assert strict_report.valid is False
    assert "annotation_set_review_not_approved:in_review" in strict_report.errors


def test_raw_media_fields_are_not_part_of_annotation_schema() -> None:
    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.validate_raw(annotation_set(video_path="/tmp/raw.mp4"))
    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.validate_raw(
            annotation_set(segments=[{**segment(), "face_landmarks": [[0.0, 0.0]]}])
        )


def test_load_rejects_missing_or_malformed_file(tmp_path: Path) -> None:
    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.load(tmp_path / "missing.json")

    broken = tmp_path / "broken.json"
    broken.write_text("{broken", encoding="utf-8")
    with pytest.raises(SegmentationValidationError):
        SegmentationValidator.load(broken)


def test_report_require_valid_raises_on_semantic_errors(
    test_registry_path: Path,
) -> None:
    registry = GlossRegistry.load(test_registry_path)
    report = SegmentationValidator.validate_raw(
        annotation_set(segments=[segment("SEG1", "NOT_IN_REGISTRY")]),
        registry=registry,
    )

    with pytest.raises(SegmentationValidationError, match="unknown_gloss_reference"):
        report.require_valid()


def test_segmentation_schema_json_documents_pydantic_fields() -> None:
    schema = json.loads(
        (REPO_ROOT / "vocabulary" / "segmentation_schema.json").read_text(
            encoding="utf-8"
        )
    )

    assert set(schema["properties"]) == set(SegmentationAnnotationSet.model_fields)
    assert set(schema["$defs"]["segment"]["properties"]) == set(
        SegmentationSegment.model_fields
    )
    assert set(schema["$defs"]["boundary_uncertainty"]["properties"]) == set(
        BoundaryUncertainty.model_fields
    )
