"""Baseline isolated-sign classifier.

A classical baseline (standardized features + SVM / random forest) is chosen
deliberately: the canonical representation is a fixed-length engineered vector,
the expected dataset is small-to-medium, and a simple model is easier to
evaluate honestly than a sequence network before real data exists.

This recognises isolated signs only; it does not model continuous TSL.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Sequence

from tsl_ml.features.temporal import FeatureSpec, default_feature_spec


class FeatureValidationError(ValueError):
    """Raised when an input vector does not match the feature specification."""


@dataclass(frozen=True)
class BaselineConfig:
    model: str = "svc"  # "svc" | "random_forest"
    C: float = 1.0
    gamma: str = "scale"
    n_estimators: int = 200
    max_depth: int | None = None
    random_state: int = 42
    # Not calibrated yet: no threshold is assumed. See predict_status().
    confidence_threshold: float | None = None

    def validate(self) -> None:
        if self.model not in ("svc", "random_forest"):
            raise ValueError(f"unsupported model: {self.model}")
        if self.confidence_threshold is not None and not 0 < self.confidence_threshold <= 1:
            raise ValueError("confidence_threshold must be in (0, 1]")

    def to_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "C": self.C,
            "gamma": self.gamma,
            "n_estimators": self.n_estimators,
            "max_depth": self.max_depth,
            "random_state": self.random_state,
            "confidence_threshold": self.confidence_threshold,
        }


@dataclass(frozen=True)
class PredictionResult:
    gloss_id: str | None
    confidence: float | None
    # "recognized" | "uncertain" | "no_sign"
    status: str


@dataclass
class TrainedBaseline:
    estimator: Any
    labels: tuple[str, ...]
    config: BaselineConfig
    feature_spec: FeatureSpec
    training_size: int

    def predict(self, features: Sequence[float]) -> str:
        vector = validate_feature_vector(features, self.feature_spec)
        return str(self.estimator.predict([vector])[0])

    def predict_proba(self, features: Sequence[float]) -> dict[str, float]:
        vector = validate_feature_vector(features, self.feature_spec)
        if not hasattr(self.estimator, "predict_proba"):
            return {}
        probabilities = self.estimator.predict_proba([vector])[0]
        return {
            str(label): float(probability)
            for label, probability in zip(self.estimator.classes_, probabilities)
        }

    def predict_status(
        self, features: Sequence[float], *, has_detection: bool = True
    ) -> PredictionResult:
        """Predict with an explicit status.

        - No detectable hand/pose -> ``no_sign`` (never a guessed gloss).
        - A threshold is applied only if one was configured; otherwise the
          result is ``recognized`` with an *uncalibrated* confidence.
        """

        if not has_detection:
            return PredictionResult(gloss_id=None, confidence=None, status="no_sign")

        probabilities = self.predict_proba(features)
        gloss_id = max(probabilities, key=probabilities.__getitem__) if probabilities else self.predict(features)
        confidence = probabilities.get(gloss_id) if probabilities else None
        threshold = self.config.confidence_threshold
        if threshold is not None and confidence is not None and confidence < threshold:
            return PredictionResult(gloss_id=gloss_id, confidence=confidence, status="uncertain")
        return PredictionResult(gloss_id=gloss_id, confidence=confidence, status="recognized")


def validate_feature_vector(
    features: Sequence[float], spec: FeatureSpec
) -> list[float]:
    if len(features) != spec.dimension:
        raise FeatureValidationError(
            f"expected {spec.dimension} features ({spec.version}), got {len(features)}"
        )
    vector: list[float] = []
    for index, value in enumerate(features):
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(float(value)):
            raise FeatureValidationError(f"feature {spec.names[index]} is not a finite number")
        vector.append(float(value))
    return vector


def build_estimator(config: BaselineConfig) -> Any:
    """Create the scikit-learn estimator (imported lazily)."""

    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC

    config.validate()
    if config.model == "svc":
        return Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "classifier",
                    # Explicit sigmoid calibration instead of SVC's deprecated
                    # internal Platt scaling. Calibration quality must still be
                    # checked on validation data before trusting confidence.
                    CalibratedClassifierCV(
                        SVC(C=config.C, gamma=config.gamma),
                        method="sigmoid",
                        cv=3,
                        ensemble=False,
                    ),
                ),
            ]
        )
    return RandomForestClassifier(
        n_estimators=config.n_estimators,
        max_depth=config.max_depth,
        random_state=config.random_state,
    )


def train_baseline(
    X: Sequence[Sequence[float]],
    y: Sequence[str],
    *,
    config: BaselineConfig | None = None,
    feature_spec: FeatureSpec | None = None,
) -> TrainedBaseline:
    """Fit the baseline; inputs are validated against the feature spec."""

    resolved_config = config or BaselineConfig()
    resolved_spec = feature_spec or default_feature_spec()
    resolved_config.validate()

    if len(X) != len(y):
        raise ValueError("X and y must have the same length")
    if len(X) < 2:
        raise ValueError("at least two training samples are required")
    if len(set(y)) < 2:
        raise ValueError("at least two distinct glosses are required for training")

    rows = [validate_feature_vector(row, resolved_spec) for row in X]
    estimator = build_estimator(resolved_config)
    estimator.fit(rows, list(y))
    return TrainedBaseline(
        estimator=estimator,
        labels=tuple(sorted(set(y))),
        config=resolved_config,
        feature_spec=resolved_spec,
        training_size=len(rows),
    )
