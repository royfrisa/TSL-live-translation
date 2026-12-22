"""Model adapters: a stable interface over any recognition implementation.

The adapter is the only place that knows about a specific model. The mock
adapter is explicitly identified (``is_mock=True``) and must never be presented
as real sign recognition.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal, Protocol, Sequence

from app.ml.model_loader import LoadedModel


class ModelInputError(ValueError):
    """Feature vector does not match the adapter's expected input."""


@dataclass(frozen=True)
class AdapterReadiness:
    status: Literal["ready", "not_configured", "error"]
    detail: str | None = None


@dataclass(frozen=True)
class PredictionResult:
    status: Literal["recognized", "uncertain"]
    gloss_id: str
    confidence: float | None


class ModelAdapter(Protocol):
    @property
    def model_id(self) -> str: ...

    @property
    def model_version(self) -> str | None: ...

    @property
    def is_mock(self) -> bool: ...

    @property
    def feature_schema_version(self) -> str: ...

    @property
    def input_dimension(self) -> int: ...

    def readiness(self) -> AdapterReadiness: ...

    def predict(self, features: Sequence[float]) -> PredictionResult: ...

    def close(self) -> None: ...


def validate_features(features: Sequence[float], dimension: int) -> list[float]:
    if len(features) != dimension:
        raise ModelInputError(f"expected {dimension} features, got {len(features)}")
    vector: list[float] = []
    for index, value in enumerate(features):
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(float(value))
        ):
            raise ModelInputError(f"feature {index} is not a finite number")
        vector.append(float(value))
    return vector


class MockModelAdapter:
    """Deterministic stand-in used only to exercise the inference pipeline.

    It performs no recognition. Every prediction it produces is flagged
    ``is_mock`` and uses the ``MOCK_`` gloss prefix.
    """

    MOCK_FEATURE_SCHEMA = "mock-features-1"

    def __init__(self, *, dimension: int = 8) -> None:
        self._dimension = dimension
        self._labels = ("MOCK_GREETING", "MOCK_THANK_YOU", "MOCK_UNKNOWN")

    @property
    def model_id(self) -> str:
        return "mock-landmark-classifier"

    @property
    def model_version(self) -> str | None:
        return "mock-0"

    @property
    def is_mock(self) -> bool:
        return True

    @property
    def feature_schema_version(self) -> str:
        return self.MOCK_FEATURE_SCHEMA

    @property
    def input_dimension(self) -> int:
        return self._dimension

    def readiness(self) -> AdapterReadiness:
        return AdapterReadiness(status="ready")

    def predict(self, features: Sequence[float]) -> PredictionResult:
        vector = validate_features(features, self._dimension)
        index = int(abs(sum(vector)) * 1000) % len(self._labels)
        # Deliberately not a calibrated probability: it is mock output.
        confidence = 0.5
        return PredictionResult(status="recognized", gloss_id=self._labels[index], confidence=confidence)

    def close(self) -> None:
        return None


class ArtifactModelAdapter:
    """Adapter around a loaded sklearn-style estimator from a verified artifact.

    The estimator must expose ``predict``; ``predict_proba`` is optional. A
    confidence threshold is used only when the artifact metadata provides one
    (calibrated on validation data by the ML owner) - none is invented here.
    """

    def __init__(self, loaded: LoadedModel) -> None:
        self._metadata = loaded.metadata
        self._estimator = loaded.estimator
        threshold = loaded.metadata.training_config.get("confidence_threshold")
        if threshold is not None and (
            not isinstance(threshold, (int, float))
            or isinstance(threshold, bool)
            or not 0 < float(threshold) <= 1
        ):
            raise ModelInputError("artifact confidence_threshold must be in (0, 1]")
        self._threshold: float | None = None if threshold is None else float(threshold)

        if not hasattr(self._estimator, "predict"):
            raise ModelInputError("model artifact does not provide predict()")
        classes = getattr(self._estimator, "classes_", None)
        if classes is not None and len(classes) < 2:
            raise ModelInputError("model artifact must know at least two classes")

    @property
    def model_id(self) -> str:
        return self._metadata.model_id

    @property
    def model_version(self) -> str | None:
        return self._metadata.model_version

    @property
    def is_mock(self) -> bool:
        return False

    @property
    def feature_schema_version(self) -> str:
        return self._metadata.feature_schema_version

    @property
    def input_dimension(self) -> int:
        return self._metadata.input_dimension

    @property
    def metadata(self) -> Any:
        return self._metadata

    def readiness(self) -> AdapterReadiness:
        return AdapterReadiness(status="ready")

    def predict(self, features: Sequence[float]) -> PredictionResult:
        vector = validate_features(features, self._metadata.input_dimension)
        label = str(self._estimator.predict([vector])[0])

        probabilities = None
        if hasattr(self._estimator, "predict_proba"):
            row = self._estimator.predict_proba([vector])[0]
            probabilities = [float(value) for value in row]
        confidence = max(probabilities) if probabilities else None

        status: Literal["recognized", "uncertain"] = "recognized"
        if self._threshold is not None and confidence is not None and confidence < self._threshold:
            status = "uncertain"
        return PredictionResult(status=status, gloss_id=label, confidence=confidence)

    def close(self) -> None:
        return None
