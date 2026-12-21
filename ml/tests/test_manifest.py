"""Provenance manifest tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tsl_ml.adapters.synthetic import generate_synthetic_samples
from tsl_ml.manifest import (
    DatasetManifest,
    ManifestError,
    build_manifest,
    file_sha256,
    read_manifest,
    write_manifest,
)


def test_manifest_counts_and_provenance(tmp_path: Path) -> None:
    samples = generate_synthetic_samples()
    source = tmp_path / "source.txt"
    source.write_text("original dataset placeholder", encoding="utf-8")

    manifest = build_manifest(
        samples,
        source_dataset="synthetic",
        source_version="1",
        source_url="https://example.test/dataset",
        download_date="2026-12-21",
        license="synthetic",
        file_paths=[source],
    )

    assert manifest.sample_count == len(samples)
    assert manifest.signer_count == len({s.signer_id for s in samples})
    assert manifest.gloss_count == len({s.gloss_id for s in samples})
    assert manifest.file_checksums["source.txt"] == file_sha256(source)
    assert manifest.preprocessing_version == samples[0].sequence.preprocessing_version


def test_manifest_round_trip(tmp_path: Path) -> None:
    manifest = build_manifest(generate_synthetic_samples()[:3], source_dataset="synthetic")
    path = tmp_path / "manifest.json"

    write_manifest(path, manifest)

    assert read_manifest(path).to_dict() == manifest.to_dict()
    assert json.loads(path.read_text())["schema_version"] == "tsl-ml-manifest-1"


def test_missing_source_file_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="not found"):
        build_manifest(
            generate_synthetic_samples()[:1],
            source_dataset="synthetic",
            file_paths=[tmp_path / "missing.npy"],
        )


def test_empty_dataset_is_rejected() -> None:
    with pytest.raises(ManifestError, match="empty"):
        build_manifest([], source_dataset="synthetic")


def test_invalid_manifest_is_rejected() -> None:
    manifest = build_manifest(generate_synthetic_samples()[:1], source_dataset="synthetic")
    broken = DatasetManifest.from_dict({**manifest.to_dict(), "file_checksums": {"a": "short"}})

    with pytest.raises(ManifestError, match="sha256"):
        broken.validate()


def test_unsupported_manifest_schema_is_rejected() -> None:
    manifest = build_manifest(generate_synthetic_samples()[:1], source_dataset="synthetic")
    broken = DatasetManifest.from_dict({**manifest.to_dict(), "schema_version": "old"})

    with pytest.raises(ManifestError, match="unsupported"):
        broken.validate()
