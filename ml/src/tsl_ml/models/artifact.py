"""Model artifact contract (versioned metadata + integrity checksum).

The backend will consume this format later without importing training code.
Artifacts stay local until dataset licensing allows distribution.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

ARTIFACT_FORMAT_VERSION = "tsl-model-artifact-1"
MODEL_FILE_NAME = "model.joblib"
METADATA_FILE_NAME = "metadata.json"


class ArtifactIntegrityError(ValueError):
    """Raised when an artifact's checksum or metadata does not match."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class ModelArtifactMetadata:
    model_id: str
    model_version: str
    dataset_source: str
    dataset_version: str | None
    preprocessing_version: str
    feature_schema_version: str
    gloss_vocabulary_version: str
    training_config: dict[str, Any]
    evaluation_metrics: dict[str, Any]
    input_dimension: int
    required_features: tuple[str, ...]
    missing_feature_handling: str
    artifact_checksum: str
    license: str
    usage_restrictions: str
    created_at: str
    format_version: str = ARTIFACT_FORMAT_VERSION
    notes: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        for name in ("model_id", "model_version", "dataset_source", "preprocessing_version",
                     "feature_schema_version", "gloss_vocabulary_version", "license",
                     "usage_restrictions", "created_at"):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} must be non-empty")
        if self.input_dimension <= 0:
            raise ValueError("input_dimension must be positive")
        if len(self.artifact_checksum) != 64:
            raise ValueError("artifact_checksum must be a sha256 hex digest")
        if self.format_version != ARTIFACT_FORMAT_VERSION:
            raise ValueError(f"unsupported artifact format: {self.format_version}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "format_version": self.format_version,
            "model_id": self.model_id,
            "model_version": self.model_version,
            "dataset_source": self.dataset_source,
            "dataset_version": self.dataset_version,
            "preprocessing_version": self.preprocessing_version,
            "feature_schema_version": self.feature_schema_version,
            "gloss_vocabulary_version": self.gloss_vocabulary_version,
            "training_config": self.training_config,
            "evaluation_metrics": self.evaluation_metrics,
            "input_dimension": self.input_dimension,
            "required_features": list(self.required_features),
            "missing_feature_handling": self.missing_feature_handling,
            "artifact_checksum": self.artifact_checksum,
            "license": self.license,
            "usage_restrictions": self.usage_restrictions,
            "created_at": self.created_at,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModelArtifactMetadata":
        return cls(
            model_id=data["model_id"],
            model_version=data["model_version"],
            dataset_source=data["dataset_source"],
            dataset_version=data.get("dataset_version"),
            preprocessing_version=data["preprocessing_version"],
            feature_schema_version=data["feature_schema_version"],
            gloss_vocabulary_version=data["gloss_vocabulary_version"],
            training_config=dict(data.get("training_config", {})),
            evaluation_metrics=dict(data.get("evaluation_metrics", {})),
            input_dimension=int(data["input_dimension"]),
            required_features=tuple(data.get("required_features", [])),
            missing_feature_handling=data["missing_feature_handling"],
            artifact_checksum=data["artifact_checksum"],
            license=data["license"],
            usage_restrictions=data["usage_restrictions"],
            created_at=data["created_at"],
            format_version=data.get("format_version", ARTIFACT_FORMAT_VERSION),
            notes=dict(data.get("notes", {})),
        )


def save_artifact(estimator: Any, metadata: ModelArtifactMetadata, directory: Path) -> ModelArtifactMetadata:
    """Persist the estimator + metadata; returns metadata with the real checksum.

    Requires joblib (a scikit-learn dependency) only at save time.
    """

    import joblib

    directory.mkdir(parents=True, exist_ok=True)
    model_path = directory / MODEL_FILE_NAME
    joblib.dump(estimator, model_path)

    final_metadata = replace(metadata, artifact_checksum=sha256_file(model_path))
    final_metadata.validate()
    (directory / METADATA_FILE_NAME).write_text(
        json.dumps(final_metadata.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return final_metadata


def load_artifact(directory: Path) -> tuple[Any, ModelArtifactMetadata]:
    """Load and verify an artifact. Raises ArtifactIntegrityError on mismatch."""

    import joblib

    metadata_path = directory / METADATA_FILE_NAME
    model_path = directory / MODEL_FILE_NAME
    if not metadata_path.is_file() or not model_path.is_file():
        raise ArtifactIntegrityError(f"incomplete artifact in {directory}")

    metadata = ModelArtifactMetadata.from_dict(json.loads(metadata_path.read_text(encoding="utf-8")))
    metadata.validate()
    actual = sha256_file(model_path)
    if actual != metadata.artifact_checksum:
        raise ArtifactIntegrityError(
            "model checksum does not match metadata; the artifact was modified or corrupted"
        )
    return joblib.load(model_path), metadata
