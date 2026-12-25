"""Bilingual caption pipeline unit and reliability tests.

Everything here uses synthetic fixtures. No real TSL gloss or translation is
represented by these values.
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
from app.services.gloss_registry import GlossRegistry
from app.services.translation_resolver import TranslationResolver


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


@pytest.fixture
def service(test_registry_path: Path) -> CaptionService:
    return CaptionService(GlossRegistry.load(test_registry_path))


@pytest.fixture
def resolver(test_registry_path: Path) -> TranslationResolver:
    return TranslationResolver(GlossRegistry.load(test_registry_path))


@pytest.fixture
def processor() -> GlossProcessor:
    return GlossProcessor()


def test_gloss_processor_accepts_single_gloss_and_preserves_metadata(
    processor: GlossProcessor,
) -> None:
    source = prediction()
    before = source.model_dump()

    sequence = processor.from_prediction(source, prediction_timestamp_ms=1234)

    assert sequence.status == "ok"
    assert sequence.glosses == ("SYNTH_GREETING",)
    assert sequence.stream_id == "stream-demo-0001"
    assert sequence.window_id == 4
    assert sequence.sequence_start == 40
    assert sequence.sequence_end == 55
    assert sequence.model_version == "mock-0"
    assert sequence.confidence == 0.7
    assert sequence.latency_ms == 9.5
    assert sequence.prediction_timestamp_ms == 1234
    assert sequence.is_mock is True
    assert source.model_dump() == before  # original prediction is untouched


def test_gloss_processor_empty_sequence_is_explicit(processor: GlossProcessor) -> None:
    sequence = processor.process_sequence(
        [], stream_id="stream-demo-0001", window_id=0
    )

    assert sequence.status == "empty"
    assert sequence.glosses == ()
    assert "empty_gloss_sequence" in sequence.issues


def test_gloss_processor_preserves_order_and_duplicates_without_mutating(
    processor: GlossProcessor,
) -> None:
    source = ["SYNTH_PHRASE_SECOND", "SYNTH_GREETING", "SYNTH_PHRASE_SECOND"]
    original = list(source)

    sequence = processor.process_sequence(
        source, stream_id="stream-demo-0001", window_id=1
    )

    assert sequence.status == "ok"
    assert sequence.glosses == (
        "SYNTH_PHRASE_SECOND",
        "SYNTH_GREETING",
        "SYNTH_PHRASE_SECOND",
    )
    assert "duplicate_gloss_at_2" in sequence.issues
    assert source == original


def test_gloss_processor_reports_malformed_entries_without_crashing(
    processor: GlossProcessor,
) -> None:
    sequence = processor.process_sequence(
        ["SYNTH_GREETING", 42, "", " BAD ", None],
        stream_id="stream-demo-0001",
        window_id=0,
    )

    assert sequence.status == "malformed"
    assert sequence.glosses == ("SYNTH_GREETING",)
    assert {
        "malformed_gloss_at_1",
        "malformed_gloss_at_2",
        "malformed_gloss_at_3",
        "malformed_gloss_at_4",
    } <= set(sequence.issues)


def test_gloss_processor_rejects_non_list_and_invalid_metadata(
    processor: GlossProcessor,
) -> None:
    from_bad_input = processor.process_sequence(
        "SYNTH_GREETING", stream_id="stream-demo-0001", window_id=0
    )
    from_bad_metadata = processor.process_sequence(
        ["SYNTH_GREETING"],
        stream_id="stream-demo-0001",
        window_id=0,
        sequence_start=5,
        sequence_end=2,
    )

    assert from_bad_input.status == "malformed"
    assert from_bad_input.glosses == ()
    assert "sequence_not_a_list" in from_bad_input.issues
    assert from_bad_metadata.status == "malformed"
    assert "sequence_end_before_start" in from_bad_metadata.issues


def test_gloss_processor_marks_non_recognition(processor: GlossProcessor) -> None:
    sequence = processor.from_prediction(
        prediction(status="no_sign_detected", gloss_id=None)
    )

    assert sequence.status == "not_recognition"
    assert sequence.glosses == ()


def test_phrase_level_mapping_is_gated_by_explicit_sequence_policy(
    service: CaptionService,
) -> None:
    update = service.caption_for_sequence(
        ["SYNTH_PHRASE_FIRST", "SYNTH_PHRASE_SECOND"],
        stream_id="stream-demo-0001",
        window_id=7,
        sequence_start=100,
        sequence_end=131,
        prediction_timestamp_ms=1766300000000,
        model_version="mock-0",
        confidence=0.6,
        latency_ms=12.0,
        is_mock=True,
    )

    assert update is not None
    assert update.caption_status == "review_required"
    assert update.thai_caption is None
    assert update.english_caption is None
    assert update.usage_note is None
    assert update.gloss_id is None
    assert update.gloss_sequence == ["SYNTH_PHRASE_FIRST", "SYNTH_PHRASE_SECOND"]
    assert update.vocabulary_version == "0.0.1-test"
    assert update.model_version == "mock-0"
    assert update.confidence == 0.6
    assert update.prediction_timestamp_ms == 1766300000000
    assert update.sequence_start == 100
    assert update.sequence_end == 131
    assert update.is_mock is True


def test_enabled_sequence_policy_emits_published_phrase_with_traceability(
    test_registry_path: Path,
) -> None:
    service = CaptionService(
        GlossRegistry.load(test_registry_path),
        enable_sequence_captions=True,
    )
    update = service.caption_for_sequence(
        ["SYNTH_PHRASE_FIRST", "SYNTH_PHRASE_SECOND"],
        stream_id="stream-demo-0001",
        window_id=7,
        sequence_start=100,
        sequence_end=131,
        prediction_timestamp_ms=1766300000000,
        model_version="mock-0",
        confidence=0.6,
        latency_ms=12.0,
        is_mock=True,
    )

    assert update is not None
    assert update.caption_status == "caption_ready"
    assert update.thai_caption == "[ทดสอบ] วลีรวม"
    assert update.english_caption == "[TEST] combined phrase"
    assert update.usage_note == "Synthetic phrase note for tests only."
    assert update.gloss_sequence == ["SYNTH_PHRASE_FIRST", "SYNTH_PHRASE_SECOND"]
    assert update.vocabulary_version == "0.0.1-test"
    assert update.is_mock is True


def test_unreviewed_phrase_mapping_does_not_fall_back_to_individual_glosses(
    service: CaptionService,
) -> None:
    update = service.caption_for_sequence(
        ["SYNTH_GREETING", "SYNTH_PHRASE_FIRST"],
        stream_id="stream-demo-0001",
        window_id=1,
    )

    assert update is not None
    assert update.caption_status == "review_required"
    assert update.thai_caption is None
    assert update.english_caption is None
    assert update.gloss_sequence == ["SYNTH_GREETING", "SYNTH_PHRASE_FIRST"]


def test_per_gloss_sequence_never_concatenates_and_preserves_order(
    service: CaptionService,
) -> None:
    partial = service.caption_for_sequence(
        ["SYNTH_GREETING", "NOT_IN_REGISTRY"],
        stream_id="stream-demo-0001",
        window_id=2,
    )
    ordered = service.caption_for_sequence(
        ["SYNTH_PHRASE_SECOND", "SYNTH_PHRASE_FIRST"],
        stream_id="stream-demo-0001",
        window_id=3,
    )

    assert partial is not None
    assert partial.caption_status == "unknown_gloss"
    assert partial.thai_caption is None
    assert partial.english_caption is None
    assert partial.gloss_sequence == ["SYNTH_GREETING", "NOT_IN_REGISTRY"]
    assert ordered is not None
    assert ordered.caption_status == "review_required"
    assert ordered.thai_caption is None
    assert ordered.english_caption is None
    assert ordered.gloss_sequence == ["SYNTH_PHRASE_SECOND", "SYNTH_PHRASE_FIRST"]


def test_duplicate_gloss_sequence_is_preserved_not_silently_deduplicated(
    service: CaptionService,
) -> None:
    update = service.caption_for_sequence(
        ["SYNTH_GREETING", "SYNTH_GREETING"],
        stream_id="stream-demo-0001",
        window_id=4,
    )

    assert update is not None
    assert update.caption_status == "review_required"
    assert update.gloss_sequence == ["SYNTH_GREETING", "SYNTH_GREETING"]
    assert update.thai_caption is None
    assert update.english_caption is None


def test_empty_and_malformed_sequences_emit_no_caption(
    service: CaptionService,
) -> None:
    assert (
        service.caption_for_sequence([], stream_id="stream-demo-0001", window_id=0)
        is None
    )
    assert (
        service.caption_for_sequence(
            ["SYNTH_GREETING", None], stream_id="stream-demo-0001", window_id=0
        )
        is None
    )


def test_single_gloss_caption_carries_sequence_metadata(
    service: CaptionService,
) -> None:
    update = service.caption_for(prediction(), prediction_timestamp_ms=1766300000000)

    assert update is not None
    assert update.gloss_id == "SYNTH_GREETING"
    assert update.gloss_sequence == ["SYNTH_GREETING"]
    assert update.sequence_start == 40
    assert update.sequence_end == 55
    assert update.model_version == "mock-0"


def test_missing_optional_metadata_is_allowed_and_not_invented(
    service: CaptionService,
) -> None:
    minimal = SignPredictionEvent.model_validate(
        {
            "stream_id": "stream-demo-0001",
            "window_id": 0,
            "sequence_start": 0,
            "sequence_end": 1,
            "status": "recognized",
            "gloss_id": "SYNTH_GREETING",
        }
    )

    update = service.caption_for(minimal)

    assert update is not None
    assert update.caption_status == "caption_ready"
    assert update.model_version is None
    assert update.confidence is None
    assert update.prediction_timestamp_ms is None
    assert update.is_mock is False


def test_pipeline_does_not_modify_the_original_prediction(
    service: CaptionService,
) -> None:
    source = prediction()
    before = source.model_dump()

    service.caption_for(source, prediction_timestamp_ms=1000)

    assert source.model_dump() == before


def test_unsupported_phrase_translation_never_returns_text(
    tmp_path: Path,
) -> None:
    document = {
        "schema_version": "1.0",
        "vocabulary_version": "0.0.1-test",
        "entries": [],
        "phrase_mappings": [
            {
                "phrase_id": "P_INCOMPLETE",
                "gloss_sequence": ["G01", "G02"],
                "display_name": "Synthetic incomplete phrase",
                "thai_caption": None,
                "english_caption": "[TEST] only English",
                "mapping_status": "pending_review",
                "review_status": "in_review",
                "workflow_status": "translation_review",
                "vocabulary_version": "0.0.1-test",
                "source_reference": "synthetic fixture",
            }
        ],
    }
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    service = CaptionService(GlossRegistry.load(path))

    update = service.caption_for_sequence(["G01", "G02"], stream_id="stream-demo-0001", window_id=0)

    assert update is not None
    assert update.caption_status == "translation_unavailable"
    assert update.thai_caption is None
    assert update.english_caption is None


def test_mapping_version_changes_are_traceable(tmp_path: Path) -> None:
    def write_registry(version: str, thai: str) -> CaptionService:
        document = {
            "schema_version": "1.0",
            "vocabulary_version": version,
            "entries": [
                {
                    "gloss_id": "G01",
                    "display_name": "Synthetic",
                    "definition": "Synthetic definition for tests only.",
                    "thai_caption": thai,
                    "english_caption": "[TEST]",
                    "mapping_status": "approved",
                    "review_status": "approved",
                    "workflow_status": "published",
                    "vocabulary_version": version,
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
            ],
        }
        path = tmp_path / f"registry-{version}.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        return CaptionService(GlossRegistry.load(path))

    first = write_registry("1.0.0", "[ทดสอบ] v1").caption_for(prediction(gloss_id="G01"))
    second = write_registry("2.0.0", "[ทดสอบ] v2").caption_for(prediction(gloss_id="G01"))

    assert first is not None and second is not None
    assert first.vocabulary_version == "1.0.0"
    assert first.thai_caption == "[ทดสอบ] v1"
    assert second.vocabulary_version == "2.0.0"
    assert second.thai_caption == "[ทดสอบ] v2"


def test_resolver_without_registry_is_unavailable() -> None:
    resolution = TranslationResolver(None).resolve(["G01"])

    assert resolution.status == "unavailable"
    assert resolution.thai_caption is None
    assert resolution.english_caption is None
    assert resolution.mapping_version is None


def test_formatter_never_formats_malformed_sequences(
    processor: GlossProcessor, resolver: TranslationResolver
) -> None:
    malformed = processor.process_sequence(
        ["SYNTH_GREETING", 5], stream_id="stream-demo-0001", window_id=0
    )
    resolution = resolver.resolve(malformed.glosses)

    assert CaptionFormatter().format(malformed, resolution) is None
