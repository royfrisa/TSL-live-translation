"""Preprocessing registry and training/inference parity tests."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from pathlib import Path

import pytest

from app.schemas.landmark_stream import LandmarkFrameMessage
from app.services.preprocessing_service import (
    FeatureExtractionUnavailableError,
    FeatureSpecMetadata,
    MockFeatureExtractor,
    PreprocessingService,
    SharedMlFeatureExtractor,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "tests" / "fixtures"


def test_mock_extractor_spec_and_output(frame_factory: Callable[..., LandmarkFrameMessage]) -> None:
    extractor = MockFeatureExtractor()
    frames = [frame_factory(sequence=index) for index in range(3)]

    vector = extractor.extract(frames)

    assert extractor.spec.version == "mock-features-1"
    assert len(vector) == extractor.spec.dimension == 8
    assert all(math.isfinite(value) for value in vector)
    assert vector == extractor.extract(frames)


def test_mock_extractor_rejects_empty_input() -> None:
    with pytest.raises(ValueError, match="no frames"):
        MockFeatureExtractor().extract([])


def test_registry_registration_and_lookup() -> None:
    extractor = MockFeatureExtractor()
    service = PreprocessingService([extractor])

    assert service.available_versions() == ["mock-features-1"]
    assert service.extractor_for("mock-features-1") is extractor
    with pytest.raises(ValueError, match="already registered"):
        service.register(extractor)


def test_registry_rejects_unknown_schema() -> None:
    service = PreprocessingService([MockFeatureExtractor()])

    with pytest.raises(FeatureExtractionUnavailableError, match="tsl-features-1"):
        service.extractor_for("tsl-features-1")


def test_shared_extractor_matches_ml_feature_spec(
    frame_factory: Callable[..., LandmarkFrameMessage],
) -> None:
    extractor = SharedMlFeatureExtractor(REPO_ROOT / "ml" / "src")
    golden = json.loads((FIXTURES / "feature_spec_v1.json").read_text(encoding="utf-8"))

    assert extractor.spec.version == golden["version"]
    assert extractor.spec.dimension == golden["dimension"]
    assert list(extractor.spec.names) == golden["names"]


def test_shared_extractor_matches_ml_golden_vector(
    frame_factory: Callable[..., LandmarkFrameMessage],
) -> None:
    # Uses the exact ML feature code, so training and inference cannot diverge.
    extractor = SharedMlFeatureExtractor(REPO_ROOT / "ml" / "src")
    golden = json.loads((FIXTURES / "feature_vector_v1.json").read_text(encoding="utf-8"))
    frame = LandmarkFrameMessage.model_validate(
        json.loads((FIXTURES / "landmark_frame_v1.json").read_text(encoding="utf-8"))
    )

    vector = extractor.extract([frame])

    assert len(vector) == len(golden["vector"])
    for actual, expected in zip(vector, golden["vector"]):
        assert actual == pytest.approx(expected, rel=1e-9, abs=1e-12)


def test_shared_extractor_rejects_invalid_path() -> None:
    with pytest.raises(FeatureExtractionUnavailableError, match="not a directory"):
        SharedMlFeatureExtractor(REPO_ROOT / "does-not-exist")


def test_feature_spec_metadata_is_frozen() -> None:
    spec = FeatureSpecMetadata(version="v", dimension=1, names=("a",))

    with pytest.raises(Exception):
        spec.version = "other"  # type: ignore[misc]
