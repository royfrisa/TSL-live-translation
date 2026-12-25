"""Gloss registry loading and validation tests (synthetic fixtures only)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.schemas.gloss import GlossEntry, PhraseMappingEntry
from app.services.gloss_registry import (
    GlossRegistry,
    GlossRegistryError,
    UnsupportedVocabularyVersion,
    default_registry_path,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def write_registry(path: Path, document: dict) -> Path:
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def base_document(entries: list[dict] | None = None, version: str = "1.0.0") -> dict:
    return {
        "schema_version": "1.0",
        "vocabulary_version": version,
        "entries": entries or [],
    }


def governance() -> dict:
    return {
        "definition": "Synthetic definition for tests only.",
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


def entry(gloss_id: str = "G01", **overrides) -> dict:
    data = {
        "gloss_id": gloss_id,
        "display_name": "Synthetic entry",
        "mapping_status": "approved",
        "review_status": "approved",
        "workflow_status": "published",
        "vocabulary_version": "1.0.0",
        "thai_caption": "[ทดสอบ]",
        "english_caption": "[TEST]",
        **governance(),
    }
    data.update(overrides)
    return data


def test_loads_the_synthetic_fixture(test_registry_path: Path) -> None:
    registry = GlossRegistry.load(test_registry_path)

    assert registry.vocabulary_version == "0.0.1-test"
    assert registry.entry_count == 10
    assert registry.approved_entry_count == 3  # published greeting + two phrase tokens
    assert registry.phrase_mapping_count == 2
    assert registry.get("SYNTH_GREETING") is not None
    assert registry.get("UNKNOWN") is None
    assert registry.get_phrase(("SYNTH_PHRASE_FIRST", "SYNTH_PHRASE_SECOND")) is not None
    assert registry.get_phrase(("SYNTH_PHRASE_SECOND", "SYNTH_PHRASE_FIRST")) is None


def test_production_registry_is_empty_and_valid() -> None:
    registry = GlossRegistry.load(default_registry_path())

    assert registry.entry_count == 0
    assert registry.approved_entry_count == 0


def test_missing_file_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(GlossRegistryError, match="not found"):
        GlossRegistry.load(tmp_path / "missing.json")


def test_invalid_json_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "registry.json"
    path.write_text("{broken", encoding="utf-8")

    with pytest.raises(GlossRegistryError, match="valid JSON"):
        GlossRegistry.load(path)


def test_unsupported_schema_version_is_rejected(tmp_path: Path) -> None:
    path = write_registry(
        tmp_path / "registry.json", {**base_document(), "schema_version": "2.0"}
    )

    with pytest.raises(GlossRegistryError):
        GlossRegistry.load(path)


def test_duplicate_gloss_id_is_rejected(tmp_path: Path) -> None:
    path = write_registry(
        tmp_path / "registry.json", base_document([entry("G01"), entry("G01")])
    )

    with pytest.raises(GlossRegistryError, match="duplicate gloss_id"):
        GlossRegistry.load(path)


def test_entry_version_must_match_registry(tmp_path: Path) -> None:
    path = write_registry(
        tmp_path / "registry.json",
        base_document([entry(vocabulary_version="9.9.9")]),
    )

    with pytest.raises(GlossRegistryError, match="vocabulary_version"):
        GlossRegistry.load(path)


def test_unsupported_vocabulary_version_is_rejected(test_registry_path: Path) -> None:
    with pytest.raises(UnsupportedVocabularyVersion):
        GlossRegistry.load(test_registry_path, supported_versions=["2.0.0"])

    registry = GlossRegistry.load(test_registry_path, supported_versions=["0.0.1-test"])
    assert registry.vocabulary_version == "0.0.1-test"


def test_invalid_entry_is_rejected(tmp_path: Path) -> None:
    path = write_registry(
        tmp_path / "registry.json",
        base_document([entry(mapping_status="maybe")]),
    )

    with pytest.raises(GlossRegistryError, match="failed validation"):
        GlossRegistry.load(path)


def test_metadata_is_validated_when_present(tmp_path: Path) -> None:
    registry_path = write_registry(tmp_path / "gloss_registry.json", base_document([entry()]))
    metadata_path = tmp_path / "registry_metadata.json"

    matching = {
        "schema_version": "1.0",
        "vocabulary_version": "1.0.0",
        "description": "d",
        "review_policy": "p",
        "provenance": "p",
        "created_at": "2026-01-01",
        "entry_count": 1,
    }
    metadata_path.write_text(json.dumps(matching), encoding="utf-8")
    assert GlossRegistry.load(registry_path, metadata_path=metadata_path).entry_count == 1

    metadata_path.write_text(json.dumps({**matching, "entry_count": 5}), encoding="utf-8")
    with pytest.raises(GlossRegistryError, match="entry_count"):
        GlossRegistry.load(registry_path, metadata_path=metadata_path)

    metadata_path.write_text(json.dumps({**matching, "vocabulary_version": "2"}), encoding="utf-8")
    with pytest.raises(GlossRegistryError, match="vocabulary_version"):
        GlossRegistry.load(registry_path, metadata_path=metadata_path)


def test_schema_json_documents_the_pydantic_entry_fields() -> None:
    schema = json.loads(
        (REPO_ROOT / "vocabulary" / "schema.json").read_text(encoding="utf-8")
    )

    documented = set(schema["$defs"]["entry"]["properties"])
    implemented = set(GlossEntry.model_fields)
    assert documented == implemented
    assert set(schema["properties"]) == {
        "schema_version",
        "vocabulary_version",
        "notice",
        "entries",
        "phrase_mappings",
    }
    assert set(schema["$defs"]["phrase_mapping"]["properties"]) == set(
        PhraseMappingEntry.model_fields
    )


def test_duplicate_phrase_ids_and_sequences_are_rejected(tmp_path: Path) -> None:
    phrase = {
        "phrase_id": "P1",
        "gloss_sequence": ["G01", "G02"],
        "display_name": "Synthetic phrase",
        "mapping_status": "approved",
        "review_status": "approved",
        "workflow_status": "published",
        "vocabulary_version": "1.0.0",
        "thai_caption": "[ทดสอบ]",
        "english_caption": "[TEST]",
        "segmentation_evidence": {
            "annotation_set_id": "SYNTH_ANNOTATION_SET",
            "annotation_schema_version": "1.0",
            "review_status": "approved",
            "reviewer_id": "SYNTH_ANNOTATION_REVIEWER",
            "reviewed_at": "2026-01-01",
        },
        **governance(),
    }

    duplicate_id = write_registry(
        tmp_path / "registry.json",
        {**base_document([entry("G01"), entry("G02")]), "phrase_mappings": [phrase, {**phrase, "gloss_sequence": ["G02", "G01"]}]},
    )
    with pytest.raises(GlossRegistryError, match="duplicate phrase_id"):
        GlossRegistry.load(duplicate_id)

    duplicate_sequence = write_registry(
        tmp_path / "registry2.json",
        {**base_document([entry("G01"), entry("G02")]), "phrase_mappings": [phrase, {**phrase, "phrase_id": "P2"}]},
    )
    with pytest.raises(GlossRegistryError, match="duplicate phrase gloss_sequence"):
        GlossRegistry.load(duplicate_sequence)


def test_phrase_mapping_version_must_match_registry(tmp_path: Path) -> None:
    phrase = {
        "phrase_id": "P1",
        "gloss_sequence": ["G01", "G02"],
        "display_name": "Synthetic phrase",
        "mapping_status": "approved",
        "review_status": "approved",
        "workflow_status": "published",
        "vocabulary_version": "9.9.9",
        "thai_caption": "[ทดสอบ]",
        "english_caption": "[TEST]",
        "segmentation_evidence": {
            "annotation_set_id": "SYNTH_ANNOTATION_SET",
            "annotation_schema_version": "1.0",
            "review_status": "approved",
            "reviewer_id": "SYNTH_ANNOTATION_REVIEWER",
            "reviewed_at": "2026-01-01",
        },
        **governance(),
    }
    path = write_registry(
        tmp_path / "registry.json",
        {**base_document([entry("G01"), entry("G02")]), "phrase_mappings": [phrase]},
    )
    with pytest.raises(GlossRegistryError, match="phrase mapping P1"):
        GlossRegistry.load(path)


def test_metadata_phrase_mapping_count_is_checked(tmp_path: Path) -> None:
    registry_path = write_registry(tmp_path / "gloss_registry.json", base_document([entry()]))
    metadata_path = tmp_path / "registry_metadata.json"
    matching = {
        "schema_version": "1.0",
        "vocabulary_version": "1.0.0",
        "description": "d",
        "review_policy": "p",
        "provenance": "p",
        "created_at": "2026-01-01",
        "entry_count": 1,
        "phrase_mapping_count": 0,
    }
    metadata_path.write_text(json.dumps(matching), encoding="utf-8")
    assert GlossRegistry.load(registry_path, metadata_path=metadata_path).phrase_mapping_count == 0

    metadata_path.write_text(json.dumps({**matching, "phrase_mapping_count": 2}), encoding="utf-8")
    with pytest.raises(GlossRegistryError, match="phrase_mapping_count"):
        GlossRegistry.load(registry_path, metadata_path=metadata_path)
