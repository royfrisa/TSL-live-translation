"""Dataset provenance manifest.

Records where data came from, under which terms, and exactly which files were
used (SHA-256). Manifests contain no personal information and no raw data.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from tsl_ml.schema import CanonicalSample

MANIFEST_SCHEMA_VERSION = "tsl-ml-manifest-1"


class ManifestError(ValueError):
    """Raised when a manifest is invalid or inconsistent with its data."""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class DatasetManifest:
    source_dataset: str
    source_version: str | None
    source_url: str | None
    download_date: str | None
    license: str | None
    file_checksums: dict[str, str]
    preprocessing_version: str
    sample_count: int
    gloss_count: int
    signer_count: int
    created_at: str
    schema_version: str = MANIFEST_SCHEMA_VERSION

    def validate(self) -> None:
        if self.schema_version != MANIFEST_SCHEMA_VERSION:
            raise ManifestError(f"unsupported manifest schema: {self.schema_version}")
        if not self.source_dataset.strip():
            raise ManifestError("source_dataset must be non-empty")
        for name, value in (
            ("sample_count", self.sample_count),
            ("gloss_count", self.gloss_count),
            ("signer_count", self.signer_count),
        ):
            if value < 0:
                raise ManifestError(f"{name} must be >= 0")
        for name, checksum in self.file_checksums.items():
            if len(checksum) != 64:
                raise ManifestError(f"checksum for {name} must be a sha256 hex digest")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "source_dataset": self.source_dataset,
            "source_version": self.source_version,
            "source_url": self.source_url,
            "download_date": self.download_date,
            "license": self.license,
            "file_checksums": dict(sorted(self.file_checksums.items())),
            "preprocessing_version": self.preprocessing_version,
            "sample_count": self.sample_count,
            "gloss_count": self.gloss_count,
            "signer_count": self.signer_count,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DatasetManifest":
        return cls(
            source_dataset=data["source_dataset"],
            source_version=data.get("source_version"),
            source_url=data.get("source_url"),
            download_date=data.get("download_date"),
            license=data.get("license"),
            file_checksums=dict(data.get("file_checksums", {})),
            preprocessing_version=data["preprocessing_version"],
            sample_count=int(data["sample_count"]),
            gloss_count=int(data["gloss_count"]),
            signer_count=int(data["signer_count"]),
            created_at=data["created_at"],
            schema_version=data.get("schema_version", MANIFEST_SCHEMA_VERSION),
        )


def build_manifest(
    samples: Iterable[CanonicalSample],
    *,
    source_dataset: str,
    source_version: str | None = None,
    source_url: str | None = None,
    download_date: str | None = None,
    license: str | None = None,
    file_paths: Iterable[Path] = (),
) -> DatasetManifest:
    """Summarize a canonical dataset and checksum its source files."""

    materialized = list(samples)
    if not materialized:
        raise ManifestError("cannot build a manifest for an empty dataset")

    checksums: dict[str, str] = {}
    for path in file_paths:
        if not path.is_file():
            raise ManifestError(f"source file not found: {path}")
        checksums[path.name] = file_sha256(path)

    manifest = DatasetManifest(
        source_dataset=source_dataset,
        source_version=source_version,
        source_url=source_url,
        download_date=download_date,
        license=license,
        file_checksums=checksums,
        preprocessing_version=materialized[0].sequence.preprocessing_version,
        sample_count=len(materialized),
        gloss_count=len({sample.gloss_id for sample in materialized}),
        signer_count=len({sample.signer_id for sample in materialized}),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    manifest.validate()
    return manifest


def write_manifest(path: Path, manifest: DatasetManifest) -> None:
    manifest.validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest.to_dict(), indent=2) + "\n", encoding="utf-8")


def read_manifest(path: Path) -> DatasetManifest:
    manifest = DatasetManifest.from_dict(json.loads(path.read_text(encoding="utf-8")))
    manifest.validate()
    return manifest
