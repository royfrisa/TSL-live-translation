"""Adapter interface, mock identification, and artifact adapter tests."""

from __future__ import annotations

import hashlib
from typing import Any, Sequence

import pytest

from app.ml.model_adapter import (
    ArtifactModelAdapter,
    MockModelAdapter,
    ModelInputError,
    validate_features,
)
from app.ml.model_loader import LoadedModel, ModelMetadata


def metadata_dict(**overrides: Any) -> dict[str, Any]:
    data = {
        "format_version": "tsl-model-artifact-1",
        "model_id": "tsl-baseline",
        "model_version": "20260101",
        "dataset_source": "synthetic",
        "dataset_version": "1",
        "preprocessing_version": "tsl-preprocess-1",
        "feature_schema_version": "tsl-features-1",
        "gloss_vocabulary_version": "v1",
        "input_dimension": 4,
        "required_features": ["a", "b", "c", "d"],
        "missing_feature_handling": "zero fill",
        "artifact_checksum": hashlib.sha256(b"x").hexdigest(),
        "license": "synthetic",
        "usage_restrictions": "test only",
        "created_at": "2026-01-01T00:00:00Z",
        "training_config": {},
        "evaluation_metrics": {},
    }
    data.update(overrides)
    return data


class FakeEstimator:
    classes_ = ["A", "B"]

    def predict(self, rows: Sequence[Sequence[float]]) -> list[str]:
        return ["B" for _ in rows]

    def predict_proba(self, rows: Sequence[Sequence[float]]) -> list[list[float]]:
        return [[0.4, 0.6] for _ in rows]


def loaded(estimator: Any, **metadata_overrides: Any) -> LoadedModel:
    return LoadedModel(
        metadata=ModelMetadata.from_dict(metadata_dict(**metadata_overrides)),
        estimator=estimator,
    )


def test_validate_features_accepts_finite_numbers() -> None:
    assert validate_features([0, 1.5, -2], 3) == [0.0, 1.5, -2.0]


@pytest.mark.parametrize(
    "features",
    [[0.0, 1.0], [0.0, float("nan"), 1.0], [0.0, float("inf"), 1.0], [0.0, True, 1.0]],
)
def test_validate_features_rejects_invalid_values(features: list[float]) -> None:
    with pytest.raises(ModelInputError):
        validate_features(features, 3)


def test_mock_adapter_is_explicitly_mock() -> None:
    adapter = MockModelAdapter()

    assert adapter.is_mock is True
    assert adapter.model_version == "mock-0"
    assert adapter.readiness().status == "ready"
    result = adapter.predict([0.1] * adapter.input_dimension)
    assert result.gloss_id.startswith("MOCK_")
    # No calibrated confidence is claimed.
    assert result.confidence == 0.5


def test_mock_adapter_is_deterministic() -> None:
    adapter = MockModelAdapter()
    features = [0.2] * adapter.input_dimension

    assert adapter.predict(features) == adapter.predict(features)


def test_artifact_adapter_predicts_with_confidence() -> None:
    adapter = ArtifactModelAdapter(loaded(FakeEstimator()))

    result = adapter.predict([0.0, 1.0, 2.0, 3.0])

    assert adapter.is_mock is False
    assert adapter.feature_schema_version == "tsl-features-1"
    assert adapter.input_dimension == 4
    assert result.gloss_id == "B"
    assert result.confidence == pytest.approx(0.6)
    assert result.status == "recognized"


def test_threshold_from_metadata_marks_uncertain() -> None:
    adapter = ArtifactModelAdapter(loaded(FakeEstimator(), training_config={"confidence_threshold": 0.9}))

    assert adapter.predict([0.0, 1.0, 2.0, 3.0]).status == "uncertain"

    adapter = ArtifactModelAdapter(loaded(FakeEstimator(), training_config={"confidence_threshold": 0.5}))
    assert adapter.predict([0.0, 1.0, 2.0, 3.0]).status == "recognized"


def test_no_threshold_means_no_uncertain_state() -> None:
    adapter = ArtifactModelAdapter(loaded(FakeEstimator()))

    result = adapter.predict([0.0, 1.0, 2.0, 3.0])

    assert result.status == "recognized"


def test_missing_predict_proba_yields_no_confidence() -> None:
    class NoProba:
        classes_ = ["A", "B"]

        def predict(self, rows: Sequence[Sequence[float]]) -> list[str]:
            return ["A" for _ in rows]

    adapter = ArtifactModelAdapter(loaded(NoProba()))

    result = adapter.predict([0.0, 1.0, 2.0, 3.0])

    assert result.confidence is None
    assert result.status == "recognized"


def test_estimator_without_predict_is_rejected() -> None:
    with pytest.raises(ModelInputError, match="predict"):
        ArtifactModelAdapter(loaded(object()))


def test_invalid_threshold_is_rejected() -> None:
    with pytest.raises(ModelInputError, match="confidence_threshold"):
        ArtifactModelAdapter(loaded(FakeEstimator(), training_config={"confidence_threshold": 2}))


def test_wrong_feature_length_is_rejected() -> None:
    adapter = ArtifactModelAdapter(loaded(FakeEstimator()))

    with pytest.raises(ModelInputError, match="expected 4"):
        adapter.predict([0.0, 1.0])


def test_single_class_estimator_is_rejected() -> None:
    class SingleClass(FakeEstimator):
        classes_ = ["A"]

    with pytest.raises(ModelInputError, match="two classes"):
        ArtifactModelAdapter(loaded(SingleClass()))
