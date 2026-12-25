"""Production caption safety tests (synthetic data only).

Verifies the Step 10 restrictions: unapproved vocabulary never captions,
unvalidated multi-gloss sequences never become sentences, phrase publication is
gated by reviews plus approved segmentation evidence and an explicit default-off
policy, and single-gloss traceability stays intact.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.schemas.prediction import SignPredictionEvent
from app.services.caption_formatter import CaptionFormatter
from app.services.caption_service import CaptionService
from app.services.gloss_processor import GlossProcessor
from app.services.gloss_registry import GlossRegistry, GlossRegistryError
from app.services.translation_resolver import ResolvedPart, TranslationResolution

REPO_ROOT = Path(__file__).resolve().parents[2]


def reviews() -> dict[str, Any]:
    return {
        "linguistic_review": {
            "reviewer_id": "SYNTH_TSL_REVIEWER",
            "role": "tsl_reviewer",
            "qualification": "Synthetic test qualification",
            "reviewed_at": "2026-01-01",
            "decision": "approved",
        },
        "translation_review": {
            "reviewer_id": "SYNTH_TRANSLATION_REVIEWER",
            "role": "translation_reviewer",
            "qualification": "Synthetic test qualification",
            "reviewed_at": "2026-01-01",
            "decision": "approved",
        },
        "approval": {
            "approver_id": "SYNTH_APPROVER",
            "role": "approver",
            "approved_at": "2026-01-01",
        },
    }


def published_entry(gloss_id: str, thai: str, english: str) -> dict[str, Any]:
    return {
        "gloss_id": gloss_id,
        "display_name": f"Synthetic {gloss_id}",
        "definition": "Synthetic definition for tests only.",
        "thai_caption": thai,
        "english_caption": english,
        "mapping_status": "approved",
        "review_status": "approved",
        "workflow_status": "published",
        "vocabulary_version": "1.0.0",
        "source_reference": "synthetic fixture",
        **reviews(),
    }


def write_registry(
    tmp_path: Path,
    *,
    entries: list[dict[str, Any]],
    phrases: list[dict[str, Any]] | None = None,
) -> GlossRegistry:
    document = {
        "schema_version": "1.0",
        "vocabulary_version": "1.0.0",
        "notice": "SYNTHETIC TEST DATA - not real TSL vocabulary.",
        "entries": entries,
        "phrase_mappings": phrases or [],
    }
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return GlossRegistry.load(path)


def prediction(gloss_id: str = "SYNTH_G01") -> SignPredictionEvent:
    return SignPredictionEvent.model_validate(
        {
            "stream_id": "stream-demo-0001",
            "window_id": 4,
            "sequence_start": 40,
            "sequence_end": 55,
            "status": "recognized",
            "gloss_id": gloss_id,
            "confidence": 0.7,
            "model_version": "mock-0",
            "latency_ms": 9.5,
            "is_mock": True,
        }
    )


def test_production_registry_is_empty_and_synthetic_fixture_is_labelled() -> None:
    production = GlossRegistry.load(REPO_ROOT / "vocabulary" / "gloss_registry.json")
    assert production.entry_count == 0
    assert production.phrase_mapping_count == 0
    assert production.approved_entry_count == 0

    raw = json.loads((REPO_ROOT / "vocabulary" / "gloss_registry.json").read_text())
    assert raw["entries"] == []
    assert raw["phrase_mappings"] == []
    assert "No verified TSL gloss mappings" in raw["notice"]

    fixture = (REPO_ROOT / "tests" / "fixtures" / "gloss_registry_test.json").read_text()
    assert "SYNTHETIC TEST DATA" in fixture


@pytest.mark.parametrize(
    ("overrides", "expected_status"),
    [
        (
            {
                "mapping_status": "draft",
                "review_status": "unreviewed",
                "workflow_status": "proposed",
            },
            "review_required",
        ),
        (
            {
                "mapping_status": "pending_review",
                "review_status": "in_review",
                "workflow_status": "linguistic_review",
            },
            "review_required",
        ),
        (
            {
                "mapping_status": "pending_review",
                "review_status": "in_review",
                "workflow_status": "translation_review",
            },
            "review_required",
        ),
        (
            {
                "mapping_status": "approved",
                "review_status": "approved",
                "workflow_status": "approved",
            },
            "review_required",
        ),
        (
            {
                "mapping_status": "pending_review",
                "review_status": "in_review",
                "workflow_status": "needs_revision",
                "status_reason": "Synthetic revision request.",
            },
            "review_required",
        ),
        (
            {
                "mapping_status": "deprecated",
                "review_status": "approved",
                "workflow_status": "deprecated",
                "status_reason": "Synthetic deprecation.",
            },
            "translation_unavailable",
        ),
        (
            {
                "mapping_status": "pending_review",
                "review_status": "rejected",
                "workflow_status": "rejected",
                "status_reason": "Synthetic rejection.",
            },
            "translation_unavailable",
        ),
        (
            {
                "mapping_status": "draft",
                "review_status": "unreviewed",
                "workflow_status": "withdrawn",
                "status_reason": "Synthetic withdrawal.",
            },
            "translation_unavailable",
        ),
    ],
)
def test_unapproved_gloss_never_exposes_captions(
    tmp_path: Path,
    overrides: dict[str, Any],
    expected_status: str,
) -> None:
    entry = {
        **published_entry("SYNTH_G01", "[ทดสอบ] หนึ่ง", "[TEST] one"),
        **overrides,
    }
    registry = write_registry(tmp_path, entries=[entry])
    service = CaptionService(registry)

    update = service.caption_for(prediction())

    assert update is not None
    assert update.caption_status == expected_status
    assert update.thai_caption is None
    assert update.english_caption is None


def test_approved_but_unpublished_gloss_is_not_counted_or_captioned(
    tmp_path: Path,
) -> None:
    entry = {
        **published_entry("SYNTH_G01", "[ทดสอบ] หนึ่ง", "[TEST] one"),
        "workflow_status": "approved",
    }
    registry = write_registry(tmp_path, entries=[entry])

    assert registry.approved_entry_count == 0
    update = CaptionService(registry).caption_for(prediction())
    assert update is not None
    assert update.caption_status == "review_required"
    assert update.thai_caption is None


def test_unapproved_phrase_never_captions_even_when_policy_enabled(
    tmp_path: Path,
) -> None:
    phrase = {
        "phrase_id": "SYNTH_P01",
        "gloss_sequence": ["SYNTH_G01", "SYNTH_G02"],
        "display_name": "Synthetic phrase",
        "definition": "Synthetic phrase definition for tests only.",
        "thai_caption": "[ทดสอบ] วลี",
        "english_caption": "[TEST] phrase",
        "mapping_status": "pending_review",
        "review_status": "in_review",
        "workflow_status": "translation_review",
        "vocabulary_version": "1.0.0",
        "source_reference": "synthetic fixture",
    }
    registry = write_registry(
        tmp_path,
        entries=[
            published_entry("SYNTH_G01", "[ทดสอบ] หนึ่ง", "[TEST] one"),
            published_entry("SYNTH_G02", "[ทดสอบ] สอง", "[TEST] two"),
        ],
        phrases=[phrase],
    )
    service = CaptionService(registry, enable_sequence_captions=True)

    update = service.caption_for_sequence(
        ["SYNTH_G01", "SYNTH_G02"], stream_id="stream-demo-0001", window_id=1
    )

    assert update is not None
    assert update.caption_status == "review_required"
    assert update.thai_caption is None
    assert update.english_caption is None


def test_unvalidated_multi_gloss_sequence_never_produces_text(
    tmp_path: Path,
) -> None:
    registry = write_registry(
        tmp_path,
        entries=[
            published_entry("SYNTH_G01", "[ทดสอบ] หนึ่ง", "[TEST] one"),
            published_entry("SYNTH_G02", "[ทดสอบ] สอง", "[TEST] two"),
        ],
    )

    for enable_sequence in (False, True):
        service = CaptionService(registry, enable_sequence_captions=enable_sequence)
        update = service.caption_for_sequence(
            ["SYNTH_G01", "SYNTH_G02"],
            stream_id="stream-demo-0001",
            window_id=2,
        )
        assert update is not None
        assert update.caption_status == "review_required"
        assert update.thai_caption is None
        assert update.english_caption is None
        assert update.gloss_sequence == ["SYNTH_G01", "SYNTH_G02"]


def test_sequence_preserves_unknown_and_unavailable_statuses(
    tmp_path: Path,
) -> None:
    deprecated = {
        **published_entry("SYNTH_DEPRECATED", "[ทดสอบ] เลิกใช้", "[TEST] deprecated"),
        "mapping_status": "deprecated",
        "workflow_status": "deprecated",
        "status_reason": "Synthetic deprecation.",
    }
    registry = write_registry(
        tmp_path,
        entries=[published_entry("SYNTH_G01", "[ทดสอบ] หนึ่ง", "[TEST] one"), deprecated],
    )
    service = CaptionService(registry)

    with_unknown = service.caption_for_sequence(
        ["SYNTH_G01", "NOT_IN_REGISTRY"], stream_id="stream-demo-0001", window_id=3
    )
    with_unavailable = service.caption_for_sequence(
        ["SYNTH_G01", "SYNTH_DEPRECATED"], stream_id="stream-demo-0001", window_id=4
    )

    assert with_unknown is not None
    assert with_unknown.caption_status == "unknown_gloss"
    assert with_unknown.thai_caption is None
    assert with_unavailable is not None
    assert with_unavailable.caption_status == "translation_unavailable"
    assert with_unavailable.thai_caption is None


def test_published_phrase_without_segmentation_evidence_is_rejected(
    tmp_path: Path,
) -> None:
    phrase = {
        "phrase_id": "SYNTH_P01",
        "gloss_sequence": ["SYNTH_G01", "SYNTH_G02"],
        "display_name": "Synthetic phrase",
        "definition": "Synthetic phrase definition for tests only.",
        "thai_caption": "[ทดสอบ] วลี",
        "english_caption": "[TEST] phrase",
        "mapping_status": "approved",
        "review_status": "approved",
        "workflow_status": "published",
        "vocabulary_version": "1.0.0",
        "source_reference": "synthetic fixture",
        **reviews(),
    }
    with pytest.raises(GlossRegistryError):
        write_registry(
            tmp_path,
            entries=[
                published_entry("SYNTH_G01", "[ทดสอบ] หนึ่ง", "[TEST] one"),
                published_entry("SYNTH_G02", "[ทดสอบ] สอง", "[TEST] two"),
            ],
            phrases=[phrase],
        )


def test_formatter_defense_in_depth_blocks_legacy_partial_and_concatenated_text() -> None:
    sequence = GlossProcessor().process_sequence(
        ["SYNTH_G01", "SYNTH_G02"], stream_id="stream-demo-0001", window_id=1
    )
    legacy_partial = TranslationResolution(
        status="partial",
        thai_caption="[ทดสอบ] หนึ่ง",
        english_caption="[TEST] one",
        parts=(
            ResolvedPart(
                gloss_id="SYNTH_G01",
                status="complete",
                thai_caption="[ทดสอบ] หนึ่ง",
                english_caption="[TEST] one",
                mapping_id="SYNTH_G01",
            ),
        ),
        mapping_ids=("SYNTH_G01",),
        mapping_version="1.0.0",
    )
    concatenated = TranslationResolution(
        status="complete",
        thai_caption="[ทดสอบ] หนึ่ง · [ทดสอบ] สอง",
        english_caption="[TEST] one · [TEST] two",
        parts=(
            ResolvedPart(
                gloss_id="SYNTH_G01",
                status="complete",
                thai_caption="[ทดสอบ] หนึ่ง",
                english_caption="[TEST] one",
                mapping_id="SYNTH_G01",
            ),
            ResolvedPart(
                gloss_id="SYNTH_G02",
                status="complete",
                thai_caption="[ทดสอบ] สอง",
                english_caption="[TEST] two",
                mapping_id="SYNTH_G02",
            ),
        ),
        mapping_ids=("SYNTH_G01", "SYNTH_G02"),
        mapping_version="1.0.0",
    )

    for resolution in (legacy_partial, concatenated):
        update = CaptionFormatter().format(sequence, resolution)
        assert update is not None
        assert update.caption_status == "review_required"
        assert update.thai_caption is None
        assert update.english_caption is None


def test_single_gloss_caption_remains_compatible_and_traceable(
    test_registry_path: Path,
) -> None:
    service = CaptionService(GlossRegistry.load(test_registry_path))

    update = service.caption_for(
        prediction("SYNTH_GREETING"), prediction_timestamp_ms=1766300000000
    )

    assert update is not None
    assert update.caption_status == "caption_ready"
    assert update.thai_caption == "[ทดสอบ] ทักทาย"
    assert update.english_caption == "[TEST] greeting"
    assert update.gloss_id == "SYNTH_GREETING"
    assert update.gloss_sequence == ["SYNTH_GREETING"]
    # Traceability to prediction and vocabulary version stays intact.
    assert update.stream_id == "stream-demo-0001"
    assert update.window_id == 4
    assert update.model_version == "mock-0"
    assert update.confidence == 0.7
    assert update.sequence_start == 40
    assert update.sequence_end == 55
    assert update.prediction_timestamp_ms == 1766300000000
    assert update.vocabulary_version == "0.0.1-test"
    assert update.is_mock is True


def test_policy_enabled_phrase_still_marks_synthetic_prediction(
    test_registry_path: Path,
) -> None:
    service = CaptionService(
        GlossRegistry.load(test_registry_path), enable_sequence_captions=True
    )

    update = service.caption_for_sequence(
        ["SYNTH_PHRASE_FIRST", "SYNTH_PHRASE_SECOND"],
        stream_id="stream-demo-0001",
        window_id=9,
        is_mock=True,
        model_version="mock-0",
    )

    assert update is not None
    assert update.caption_status == "caption_ready"
    assert update.thai_caption == "[ทดสอบ] วลีรวม"
    assert update.english_caption == "[TEST] combined phrase"
    assert update.gloss_sequence == ["SYNTH_PHRASE_FIRST", "SYNTH_PHRASE_SECOND"]
    assert update.vocabulary_version == "0.0.1-test"
    assert update.is_mock is True
