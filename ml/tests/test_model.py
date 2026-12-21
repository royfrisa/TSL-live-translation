"""Baseline model and artifact contract tests (synthetic vectors only)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from tsl_ml.features.temporal import default_feature_spec
from tsl_ml.models.artifact import (
    ArtifactIntegrityError,
    ModelArtifactMetadata,
    load_artifact,
    save_artifact,
)
from tsl_ml.models.baseline import (
    BaselineConfig,
    FeatureValidationError,
    TrainedBaseline,
    train_baseline,
    validate_feature_vector,
)

SPEC = default_feature_spec()
ZERO_VECTOR = [0.0] * SPEC.dimension


def training_data():
    # Two clearly separated synthetic classes.
    X = [[float(value)] + [0.0] * (SPEC.dimension - 1) for value in (0.0, 0.1, 0.2)] + [
        [float(value)] + [0.0] * (SPEC.dimension - 1) for value in (5.0, 5.1, 5.2)
    ]
    y = ["A", "A", "A", "B", "B", "B"]
    return X, y


def test_training_is_deterministic() -> None:
    X, y = training_data()

    first = train_baseline(X, y)
    second = train_baseline(X, y)

    assert [first.predict(row) for row in X] == [second.predict(row) for row in X]


def test_predictions_are_known_labels() -> None:
    X, y = training_data()
    trained = train_baseline(X, y)

    assert trained.predict([5.0] + [0.0] * (SPEC.dimension - 1)) == "B"
    assert trained.labels == ("A", "B")


def test_random_forest_option() -> None:
    X, y = training_data()
    trained = train_baseline(X, y, config=BaselineConfig(model="random_forest", n_estimators=10))

    assert trained.predict([0.1] + [0.0] * (SPEC.dimension - 1)) == "A"


def test_invalid_feature_vectors_are_rejected() -> None:
    trained = train_baseline(*training_data())

    with pytest.raises(FeatureValidationError, match="expected"):
        trained.predict([0.0])
    with pytest.raises(FeatureValidationError, match="finite"):
        trained.predict([float("nan")] + [0.0] * (SPEC.dimension - 1))
    with pytest.raises(FeatureValidationError, match="finite"):
        validate_feature_vector([float("inf")] + [0.0] * (SPEC.dimension - 1), SPEC)


def test_training_requires_two_classes() -> None:
    with pytest.raises(ValueError, match="distinct glosses"):
        train_baseline([ZERO_VECTOR, ZERO_VECTOR], ["A", "A"])


def test_training_requires_matching_lengths() -> None:
    with pytest.raises(ValueError, match="same length"):
        train_baseline([ZERO_VECTOR], ["A", "B"])


def test_invalid_config_is_rejected() -> None:
    with pytest.raises(ValueError, match="unsupported model"):
        BaselineConfig(model="transformer").validate()
    with pytest.raises(ValueError, match="confidence_threshold"):
        BaselineConfig(confidence_threshold=1.5).validate()


class FakeEstimator:
    classes_ = ["A", "B"]

    def predict(self, rows):
        return ["B" for _ in rows]

    def predict_proba(self, rows):
        return [[0.4, 0.6] for _ in rows]


def fake_trained(threshold: float | None) -> TrainedBaseline:
    return TrainedBaseline(
        estimator=FakeEstimator(),
        labels=("A", "B"),
        config=BaselineConfig(confidence_threshold=threshold),
        feature_spec=SPEC,
        training_size=2,
    )


def test_no_detection_returns_no_sign() -> None:
    result = fake_trained(None).predict_status(ZERO_VECTOR, has_detection=False)

    assert result.status == "no_sign"
    assert result.gloss_id is None
    assert result.confidence is None


def test_no_threshold_means_recognized_with_uncalibrated_confidence() -> None:
    result = fake_trained(None).predict_status(ZERO_VECTOR)

    assert result == type(result)(gloss_id="B", confidence=0.6, status="recognized")


def test_threshold_can_mark_uncertain() -> None:
    assert fake_trained(0.9).predict_status(ZERO_VECTOR).status == "uncertain"
    assert fake_trained(0.5).predict_status(ZERO_VECTOR).status == "recognized"


def metadata(checksum: str = "0" * 64) -> ModelArtifactMetadata:
    return ModelArtifactMetadata(
        model_id="tsl-baseline",
        model_version="1",
        dataset_source="synthetic",
        dataset_version="1",
        preprocessing_version="tsl-preprocess-1",
        feature_schema_version=SPEC.version,
        gloss_vocabulary_version="v1",
        training_config={"model": "svc"},
        evaluation_metrics={"macro_f1": 0.5},
        input_dimension=SPEC.dimension,
        required_features=SPEC.names,
        missing_feature_handling="zero fill with presence indicator features",
        artifact_checksum=checksum,
        license="synthetic",
        usage_restrictions="test only",
        created_at="2026-01-01T00:00:00Z",
    )


def test_artifact_round_trip_with_checksum(tmp_path: Path) -> None:
    saved = save_artifact({"weights": [1, 2, 3]}, metadata(), tmp_path)

    assert len(saved.artifact_checksum) == 64
    assert saved.artifact_checksum != "0" * 64
    model, loaded = load_artifact(tmp_path)
    assert model == {"weights": [1, 2, 3]}
    assert loaded.to_dict() == saved.to_dict()


def test_tampered_artifact_is_rejected(tmp_path: Path) -> None:
    save_artifact({"weights": [1]}, metadata(), tmp_path)
    (tmp_path / "model.joblib").write_bytes(b"tampered")

    with pytest.raises(ArtifactIntegrityError, match="checksum"):
        load_artifact(tmp_path)


def test_incomplete_artifact_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ArtifactIntegrityError, match="incomplete"):
        load_artifact(tmp_path)


def test_metadata_requires_checksum_and_dimension() -> None:
    with pytest.raises(ValueError, match="checksum"):
        replace(metadata(), artifact_checksum="short").validate()
    with pytest.raises(ValueError, match="input_dimension"):
        replace(metadata(), input_dimension=0).validate()


def test_metadata_serialization_is_lossless() -> None:
    original = metadata()

    restored = ModelArtifactMetadata.from_dict(json.loads(json.dumps(original.to_dict())))

    assert restored.to_dict() == original.to_dict()
