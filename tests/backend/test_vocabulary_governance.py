"""Vocabulary governance validation tests (all data is synthetic)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.schemas.gloss import GlossEntry, PhraseMappingEntry
from app.services.gloss_registry import GlossRegistry, GlossRegistryError
from app.services.translation_resolver import TranslationResolver

SYNTH_NOTICE = "SYNTHETIC TEST DATA - not real TSL vocabulary."


def reviews() -> dict:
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


def published_entry(gloss_id: str = "SYNTH_G01", **overrides) -> dict:
    data = {
        "gloss_id": gloss_id,
        "display_name": "Synthetic gloss",
        "definition": "Synthetic definition for tests only.",
        "thai_caption": "[ทดสอบ] หนึ่ง",
        "english_caption": "[TEST] one",
        "mapping_status": "approved",
        "review_status": "approved",
        "workflow_status": "published",
        "vocabulary_version": "1.0.0",
        "source_reference": "synthetic fixture",
        **reviews(),
    }
    data.update(overrides)
    return data


def proposed_entry(gloss_id: str = "SYNTH_G01", **overrides) -> dict:
    data = {
        "gloss_id": gloss_id,
        "display_name": "Synthetic proposal",
        "thai_caption": "[ทดสอบ] เสนอ",
        "english_caption": "[TEST] proposal",
        "mapping_status": "draft",
        "review_status": "unreviewed",
        "workflow_status": "proposed",
        "vocabulary_version": "1.0.0",
        "source_reference": "synthetic fixture",
    }
    data.update(overrides)
    return data


def phrase(phrase_id: str = "SYNTH_P01", **overrides) -> dict:
    data = {
        "phrase_id": phrase_id,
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
        "segmentation_evidence": {
            "annotation_set_id": "SYNTH_ANNOTATION_SET",
            "annotation_schema_version": "1.0",
            "review_status": "approved",
            "reviewer_id": "SYNTH_ANNOTATION_REVIEWER",
            "reviewed_at": "2026-01-01",
        },
        **reviews(),
    }
    data.update(overrides)
    return data


def write_document(path: Path, *, entries: list[dict], phrases: list[dict] | None = None) -> Path:
    document = {
        "schema_version": "1.0",
        "vocabulary_version": "1.0.0",
        "notice": SYNTH_NOTICE,
        "entries": entries,
        "phrase_mappings": phrases or [],
    }
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_valid_proposed_entry_loads_but_is_not_production_approved(tmp_path: Path) -> None:
    registry = GlossRegistry.load(
        write_document(tmp_path / "registry.json", entries=[proposed_entry()])
    )

    assert registry.entry_count == 1
    assert registry.approved_entry_count == 0
    entry = registry.get("SYNTH_G01")
    assert entry is not None
    assert entry.workflow_status == "proposed"
    resolution = TranslationResolver(registry).resolve(["SYNTH_G01"])
    assert resolution.status == "review_required"
    assert resolution.thai_caption is None


def test_published_entry_with_full_human_governance_loads(tmp_path: Path) -> None:
    registry = GlossRegistry.load(
        write_document(tmp_path / "registry.json", entries=[published_entry()])
    )

    assert registry.approved_entry_count == 1
    entry = registry.get("SYNTH_G01")
    assert entry is not None
    assert entry.workflow_status == "published"
    assert entry.linguistic_review is not None
    assert entry.linguistic_review.role == "tsl_reviewer"
    assert entry.translation_review is not None
    assert entry.translation_review.role == "translation_reviewer"
    assert entry.approval is not None


def test_missing_provenance_is_rejected(tmp_path: Path) -> None:
    no_source = proposed_entry(source_reference=None)
    with pytest.raises(GlossRegistryError):
        GlossRegistry.load(write_document(tmp_path / "a.json", entries=[no_source]))

    blank_source = proposed_entry(source_reference="   ")
    with pytest.raises(GlossRegistryError):
        GlossRegistry.load(write_document(tmp_path / "b.json", entries=[blank_source]))


@pytest.mark.parametrize(
    "missing_field",
    ["linguistic_review", "translation_review", "approval", "definition"],
)
def test_published_entry_missing_reviewer_or_approval_is_rejected(
    tmp_path: Path, missing_field: str
) -> None:
    entry = published_entry(**{missing_field: None})
    with pytest.raises(GlossRegistryError):
        GlossRegistry.load(write_document(tmp_path / "registry.json", entries=[entry]))


def test_unapproved_entry_claiming_publication_is_rejected(tmp_path: Path) -> None:
    entry = published_entry(mapping_status="pending_review", review_status="in_review")
    with pytest.raises(GlossRegistryError):
        GlossRegistry.load(write_document(tmp_path / "registry.json", entries=[entry]))


def test_approved_entry_with_missing_translation_is_rejected(tmp_path: Path) -> None:
    for overrides in ({"thai_caption": None}, {"english_caption": None}):
        with pytest.raises(GlossRegistryError):
            GlossRegistry.load(
                write_document(
                    tmp_path / f"registry-{list(overrides)[0]}.json",
                    entries=[published_entry(**overrides)],
                )
            )


def test_entry_and_phrase_version_mismatch_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(GlossRegistryError, match="vocabulary_version"):
        GlossRegistry.load(
            write_document(
                tmp_path / "entry-version.json",
                entries=[published_entry(vocabulary_version="9.9.9")],
            )
        )

    with pytest.raises(GlossRegistryError, match="phrase mapping SYNTH_P01"):
        GlossRegistry.load(
            write_document(
                tmp_path / "phrase-version.json",
                entries=[published_entry("SYNTH_G01"), published_entry("SYNTH_G02")],
                phrases=[phrase(vocabulary_version="9.9.9")],
            )
        )


def test_duplicate_gloss_id_is_rejected_with_governance(tmp_path: Path) -> None:
    with pytest.raises(GlossRegistryError, match="duplicate gloss_id"):
        GlossRegistry.load(
            write_document(
                tmp_path / "registry.json",
                entries=[published_entry("SYNTH_G01"), proposed_entry("SYNTH_G01")],
            )
        )


def test_invalid_workflow_approval_transition_is_rejected(tmp_path: Path) -> None:
    approved_but_not_reviewed = published_entry(
        workflow_status="translation_review",
        mapping_status="approved",
        review_status="approved",
    )
    with pytest.raises(GlossRegistryError):
        GlossRegistry.load(
            write_document(tmp_path / "a.json", entries=[approved_but_not_reviewed])
        )

    wrong_review_decision = published_entry(
        linguistic_review={
            **reviews()["linguistic_review"],
            "decision": "changes_requested",
        }
    )
    with pytest.raises(GlossRegistryError):
        GlossRegistry.load(
            write_document(tmp_path / "b.json", entries=[wrong_review_decision])
        )

    wrong_reviewer_role = published_entry(
        translation_review={
            **reviews()["translation_review"],
            "role": "tsl_reviewer",
        }
    )
    with pytest.raises(GlossRegistryError):
        GlossRegistry.load(
            write_document(tmp_path / "c.json", entries=[wrong_reviewer_role])
        )


def test_deprecated_entry_is_preserved_for_audit_but_not_captioned(tmp_path: Path) -> None:
    entry = published_entry(
        workflow_status="deprecated",
        mapping_status="deprecated",
        status_reason="Superseded by a synthetic update.",
    )
    registry = GlossRegistry.load(write_document(tmp_path / "registry.json", entries=[entry]))

    assert registry.approved_entry_count == 0
    resolution = TranslationResolver(registry).resolve(["SYNTH_G01"])
    assert resolution.status == "unavailable"
    assert resolution.thai_caption is None


def test_alternative_regional_forms_are_allowed(tmp_path: Path) -> None:
    entry = published_entry(
        alternatives=[
            {
                "thai_caption": "[ทดสอบ] รูปแบบภูมิภาคหนึ่ง",
                "english_caption": "[TEST] regional form one",
                "context": "Synthetic regional variant",
            },
            {
                "thai_caption": "[ทดสอบ] รูปแบบภูมิภาคสอง",
                "english_caption": "[TEST] regional form two",
                "context": "Synthetic regional variant",
            },
        ]
    )
    registry = GlossRegistry.load(write_document(tmp_path / "registry.json", entries=[entry]))
    loaded = registry.get("SYNTH_G01")

    assert loaded is not None
    assert len(loaded.alternatives) == 2
    assert loaded.alternatives[0].thai_caption != loaded.thai_caption


def test_phrase_mapping_requires_governance_and_segmentation_evidence(tmp_path: Path) -> None:
    lacking_reviews = phrase(
        linguistic_review=None,
        translation_review=None,
        approval=None,
    )
    with pytest.raises(GlossRegistryError):
        GlossRegistry.load(
            write_document(
                tmp_path / "a.json",
                entries=[published_entry("SYNTH_G01"), published_entry("SYNTH_G02")],
                phrases=[lacking_reviews],
            )
        )

    lacking_evidence = phrase(segmentation_evidence=None)
    with pytest.raises(GlossRegistryError):
        GlossRegistry.load(
            write_document(
                tmp_path / "b.json",
                entries=[published_entry("SYNTH_G01"), published_entry("SYNTH_G02")],
                phrases=[lacking_evidence],
            )
        )

    valid = phrase()
    registry = GlossRegistry.load(
        write_document(
            tmp_path / "c.json",
            entries=[published_entry("SYNTH_G01"), published_entry("SYNTH_G02")],
            phrases=[valid],
        )
    )
    assert registry.phrase_mapping_count == 1
    loaded = registry.get_phrase(("SYNTH_G01", "SYNTH_G02"))
    assert loaded is not None
    assert loaded.segmentation_evidence is not None
    assert loaded.segmentation_evidence.annotation_set_id == "SYNTH_ANNOTATION_SET"


def test_contribution_templates_are_valid_but_never_approved() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    gloss_template = json.loads(
        (repo_root / "vocabulary" / "templates" / "gloss_entry.template.json").read_text(
            encoding="utf-8"
        )
    )
    phrase_template = json.loads(
        (repo_root / "vocabulary" / "templates" / "phrase_mapping.template.json").read_text(
            encoding="utf-8"
        )
    )

    assert "TEMPLATE ONLY" in gloss_template["notice"]
    assert "TEMPLATE ONLY" in phrase_template["notice"]

    entry = GlossEntry.model_validate(gloss_template["entry"])
    assert entry.workflow_status == "proposed"
    assert entry.mapping_status == "draft"
    assert entry.review_status == "unreviewed"
    assert entry.linguistic_review is None
    assert entry.translation_review is None
    assert entry.approval is None

    phrase = PhraseMappingEntry.model_validate(phrase_template["phrase_mapping"])
    assert phrase.workflow_status == "proposed"
    assert phrase.mapping_status == "draft"
    assert phrase.review_status == "unreviewed"
    assert phrase.segmentation_evidence is None


def test_production_registry_and_metadata_load_empty() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    registry = GlossRegistry.load(
        repo_root / "vocabulary" / "gloss_registry.json",
        metadata_path=repo_root / "vocabulary" / "registry_metadata.json",
    )

    assert registry.entry_count == 0
    assert registry.phrase_mapping_count == 0
    assert registry.approved_entry_count == 0


def test_phrase_production_caption_is_disabled_by_default_even_when_published(
    tmp_path: Path,
) -> None:
    registry = GlossRegistry.load(
        write_document(
            tmp_path / "registry.json",
            entries=[published_entry("SYNTH_G01"), published_entry("SYNTH_G02")],
            phrases=[phrase()],
        )
    )

    # Stage 10 production restriction: the resolver's default policy must not
    # expose a concatenated or unvalidated phrase caption.
    resolution = TranslationResolver(registry).resolve(("SYNTH_G01", "SYNTH_G02"))
    assert resolution.status != "complete"
    assert resolution.thai_caption is None
    assert resolution.english_caption is None
