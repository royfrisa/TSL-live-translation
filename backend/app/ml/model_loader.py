"""Trusted model artifact loading and metadata validation.

Artifact format (``tsl-model-artifact-1``, produced by the ML pipeline):
    <dir>/metadata.json   versioned metadata (see docs/MODEL_ARTIFACT_FORMAT.md)
    <dir>/model.joblib    serialized estimator, SHA-256 recorded in metadata

Security notes:
- Only load artifacts from a trusted location. The checksum proves integrity
  (the file matches the metadata), not that the file is safe.
- Deserialization of joblib/pickle files can execute code; never load files
  from untrusted sources.
- Validation happens before deserialization: format, metadata shape, checksum,
  feature-schema and model-version compatibility.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

ARTIFACT_FORMAT_VERSION = "tsl-model-artifact-1"
MODEL_FILE_NAME = "model.joblib"
METADATA_FILE_NAME = "metadata.json"


class ModelArtifactError(RuntimeError):
    """The artifact is missing, malformed, or incompatible."""


class ModelDependencyError(ModelArtifactError):
    """The runtime needed to deserialize the model is not installed."""


@dataclass(frozen=True)
class ModelMetadata:
    format_version: str
    model_id: str
    model_version: str
    dataset_source: str
    dataset_version: str | None
    preprocessing_version: str
    feature_schema_version: str
    gloss_vocabulary_version: str
    input_dimension: int
    required_features: tuple[str, ...]
    missing_feature_handling: str
    artifact_checksum: str
    license: str
    usage_restrictions: str
    created_at: str
    training_config: dict[str, Any]
    evaluation_metrics: dict[str, Any]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModelMetadata":
        if not isinstance(data, dict):
            raise ModelArtifactError("metadata must be a JSON object")

        required = (
            "format_version",
            "model_id",
            "model_version",
            "dataset_source",
            "preprocessing_version",
            "feature_schema_version",
            "gloss_vocabulary_version",
            "input_dimension",
            "missing_feature_handling",
            "artifact_checksum",
            "license",
            "usage_restrictions",
            "created_at",
        )
        for name in required:
            value = data.get(name)
            if value is None or (isinstance(value, str) and not value.strip()):
                raise ModelArtifactError(f"metadata.{name} is required")

        if data["format_version"] != ARTIFACT_FORMAT_VERSION:
            raise ModelArtifactError(
                f"unsupported artifact format: {data['format_version']!r}"
            )

        checksum = data["artifact_checksum"]
        if not isinstance(checksum, str) or len(checksum) != 64:
            raise ModelArtifactError("metadata.artifact_checksum must be a sha256 hex digest")

        dimension = data["input_dimension"]
        if not isinstance(dimension, int) or isinstance(dimension, bool) or dimension <= 0:
            raise ModelArtifactError("metadata.input_dimension must be a positive integer")

        required_features = data.get("required_features", [])
        if not isinstance(required_features, list) or not all(
            isinstance(name, str) for name in required_features
        ):
            raise ModelArtifactError("metadata.required_features must be a list of strings")

        return cls(
            format_version=data["format_version"],
            model_id=str(data["model_id"]),
            model_version=str(data["model_version"]),
            dataset_source=str(data["dataset_source"]),
            dataset_version=data.get("dataset_version"),
            preprocessing_version=str(data["preprocessing_version"]),
            feature_schema_version=str(data["feature_schema_version"]),
            gloss_vocabulary_version=str(data["gloss_vocabulary_version"]),
            input_dimension=dimension,
            required_features=tuple(required_features),
            missing_feature_handling=str(data["missing_feature_handling"]),
            artifact_checksum=checksum,
            license=str(data["license"]),
            usage_restrictions=str(data["usage_restrictions"]),
            created_at=str(data["created_at"]),
            training_config=dict(data.get("training_config", {})),
            evaluation_metrics=dict(data.get("evaluation_metrics", {})),
        )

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
            "input_dimension": self.input_dimension,
            "required_features": list(self.required_features),
            "missing_feature_handling": self.missing_feature_handling,
            "artifact_checksum": self.artifact_checksum,
            "license": self.license,
            "usage_restrictions": self.usage_restrictions,
            "created_at": self.created_at,
            "training_config": self.training_config,
            "evaluation_metrics": self.evaluation_metrics,
        }


@dataclass(frozen=True)
class LoadedModel:
    metadata: ModelMetadata
    estimator: Any


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _default_deserializer(path: Path) -> Any:
    try:
        import joblib
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise ModelDependencyError(
            "Loading a model artifact requires the ML dependencies "
            "(joblib/scikit-learn). Install backend/requirements-ml.txt."
        ) from exc
    return joblib.load(path)


def load_model_artifact(
    directory: Path,
    *,
    expected_feature_schema: str | None = None,
    expected_model_version: str | None = None,
    deserializer: Callable[[Path], Any] | None = None,
) -> LoadedModel:
    """Validate an artifact directory and deserialize the estimator."""

    if not isinstance(directory, Path):
        directory = Path(directory)
    metadata_path = directory / METADATA_FILE_NAME
    model_path = directory / MODEL_FILE_NAME

    if not directory.is_dir():
        raise ModelArtifactError(f"artifact directory does not exist: {directory}")
    if not metadata_path.is_file() or not model_path.is_file():
        raise ModelArtifactError("artifact is incomplete (metadata.json and model.joblib required)")

    try:
        raw = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ModelArtifactError("metadata.json is not valid JSON") from exc

    metadata = ModelMetadata.from_dict(raw)

    actual_checksum = sha256_file(model_path)
    if actual_checksum != metadata.artifact_checksum:
        raise ModelArtifactError("model checksum does not match metadata")

    if expected_feature_schema is not None and metadata.feature_schema_version != expected_feature_schema:
        raise ModelArtifactError(
            "model feature schema is incompatible with this deployment"
        )
    if expected_model_version is not None and metadata.model_version != expected_model_version:
        raise ModelArtifactError("unexpected model version")

    load = deserializer or _default_deserializer
    try:
        estimator = load(model_path)
    except ModelArtifactError:
        raise
    except Exception as exc:
        raise ModelArtifactError("model file could not be deserialized") from exc

    return LoadedModel(metadata=metadata, estimator=estimator)
