"""Model artifact loading, integrity, and metadata validation tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from app.ml.model_loader import (
    ModelArtifactError,
    ModelMetadata,
    load_model_artifact,
)

MODEL_BYTES = b"fake-model-bytes"


def metadata_dict(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "format_version": "tsl-model-artifact-1",
        "model_id": "tsl-baseline",
        "model_version": "20260101",
        "dataset_source": "synthetic",
        "dataset_version": "1",
        "preprocessing_version": "tsl-preprocess-1",
        "feature_schema_version": "tsl-features-1",
        "gloss_vocabulary_version": "v1",
        "input_dimension": 57,
        "required_features": ["f0", "f1"],
        "missing_feature_handling": "zero fill with presence indicators",
        "artifact_checksum": hashlib.sha256(MODEL_BYTES).hexdigest(),
        "license": "synthetic",
        "usage_restrictions": "test only",
        "created_at": "2026-01-01T00:00:00Z",
        "training_config": {"confidence_threshold": None},
        "evaluation_metrics": {},
    }
    data.update(overrides)
    return data


def write_artifact(directory: Path, **overrides: Any) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "model.joblib").write_bytes(MODEL_BYTES)
    (directory / "metadata.json").write_text(json.dumps(metadata_dict(**overrides)), encoding="utf-8")
    return directory


def fake_deserializer(path: Path) -> Any:
    return {"loaded_from": path.name}


def test_valid_artifact_loads(tmp_path: Path) -> None:
    directory = write_artifact(tmp_path / "artifact")

    loaded = load_model_artifact(directory, deserializer=fake_deserializer)

    assert loaded.metadata.model_id == "tsl-baseline"
    assert loaded.metadata.feature_schema_version == "tsl-features-1"
    assert loaded.estimator == {"loaded_from": "model.joblib"}


def test_missing_directory_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ModelArtifactError, match="does not exist"):
        load_model_artifact(tmp_path / "nope", deserializer=fake_deserializer)


def test_incomplete_artifact_is_rejected(tmp_path: Path) -> None:
    directory = tmp_path / "artifact"
    directory.mkdir()
    (directory / "metadata.json").write_text(json.dumps(metadata_dict()), encoding="utf-8")

    with pytest.raises(ModelArtifactError, match="incomplete"):
        load_model_artifact(directory, deserializer=fake_deserializer)


def test_invalid_json_metadata_is_rejected(tmp_path: Path) -> None:
    directory = write_artifact(tmp_path / "artifact")
    (directory / "metadata.json").write_text("{broken", encoding="utf-8")

    with pytest.raises(ModelArtifactError, match="valid JSON"):
        load_model_artifact(directory, deserializer=fake_deserializer)


def test_checksum_mismatch_is_rejected_before_deserialization(tmp_path: Path) -> None:
    directory = write_artifact(tmp_path / "artifact")
    (directory / "model.joblib").write_bytes(b"tampered")
    deserializer_called = False

    def spy(path: Path) -> Any:
        nonlocal deserializer_called
        deserializer_called = True
        return {}

    with pytest.raises(ModelArtifactError, match="checksum"):
        load_model_artifact(directory, deserializer=spy)
    assert deserializer_called is False


def test_unsupported_format_is_rejected(tmp_path: Path) -> None:
    directory = write_artifact(tmp_path / "artifact", format_version="tsl-model-artifact-0")

    with pytest.raises(ModelArtifactError, match="unsupported artifact format"):
        load_model_artifact(directory, deserializer=fake_deserializer)


@pytest.mark.parametrize(
    "overrides",
    [
        {"model_id": ""},
        {"model_version": ""},
        {"feature_schema_version": ""},
        {"artifact_checksum": "short"},
        {"input_dimension": 0},
        {"input_dimension": -3},
        {"required_features": "f0"},
        {"created_at": ""},
    ],
)
def test_invalid_metadata_is_rejected(tmp_path: Path, overrides: dict[str, Any]) -> None:
    directory = write_artifact(tmp_path / "artifact", **overrides)

    with pytest.raises(ModelArtifactError):
        load_model_artifact(directory, deserializer=fake_deserializer)


def test_feature_schema_mismatch_is_rejected(tmp_path: Path) -> None:
    directory = write_artifact(tmp_path / "artifact")

    with pytest.raises(ModelArtifactError, match="feature schema"):
        load_model_artifact(
            directory, expected_feature_schema="tsl-features-2", deserializer=fake_deserializer
        )


def test_unexpected_model_version_is_rejected(tmp_path: Path) -> None:
    directory = write_artifact(tmp_path / "artifact")

    with pytest.raises(ModelArtifactError, match="model version"):
        load_model_artifact(
            directory, expected_model_version="other", deserializer=fake_deserializer
        )


def test_deserialization_failure_is_wrapped(tmp_path: Path) -> None:
    directory = write_artifact(tmp_path / "artifact")

    def failing(path: Path) -> Any:
        raise RuntimeError("joblib exploded")

    with pytest.raises(ModelArtifactError, match="deserialized"):
        load_model_artifact(directory, deserializer=failing)


def test_metadata_round_trip() -> None:
    original = ModelMetadata.from_dict(metadata_dict())

    assert ModelMetadata.from_dict(original.to_dict()) == original
