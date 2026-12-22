"""Preprocessing registry for inference.

Feature extraction must be identical to training. Instead of re-implementing
the ML feature code in the backend, extractors are registered by feature
schema version:

- ``MockFeatureExtractor`` (mock provider only)
- ``SharedMlFeatureExtractor`` imports the exact code from ``ml/src/tsl_ml``
  (requires ``ML_SRC_PATH``, pure Python, no ML dependencies).

If no extractor is registered for a model's feature schema, inference refuses
to run rather than silently transforming the data differently.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence

from app.schemas.landmark_stream import LandmarkFrameMessage


class FeatureExtractionUnavailableError(RuntimeError):
    """No compatible extractor is registered for a feature schema version."""


@dataclass(frozen=True)
class FeatureSpecMetadata:
    version: str
    dimension: int
    names: tuple[str, ...]


class FeatureExtractor(Protocol):
    @property
    def spec(self) -> FeatureSpecMetadata: ...

    def extract(self, frames: Sequence[LandmarkFrameMessage]) -> list[float]: ...


class MockFeatureExtractor:
    """Deterministic mock features (8 dimensions). Not real TSL features."""

    _SPEC = FeatureSpecMetadata(
        version="mock-features-1",
        dimension=8,
        names=(
            "mock_frame_count",
            "mock_hand_total",
            "mock_pose_total",
            "mock_face_total",
            "mock_mean_x",
            "mock_mean_y",
            "mock_mean_z",
            "mock_duration_ms",
        ),
    )

    @property
    def spec(self) -> FeatureSpecMetadata:
        return self._SPEC

    def extract(self, frames: Sequence[LandmarkFrameMessage]) -> list[float]:
        if not frames:
            raise ValueError("cannot extract features from no frames")
        points = [
            point
            for frame in frames
            for hand in frame.hands
            for point in hand.landmarks
        ] + [point for frame in frames if frame.pose for point in frame.pose.landmarks]
        count = max(1, len(points))
        duration = frames[-1].captured_at_ms - frames[0].captured_at_ms
        return [
            float(len(frames)),
            float(sum(len(frame.hands) for frame in frames)),
            float(sum(1 for frame in frames if frame.pose is not None)),
            float(sum(1 for frame in frames if frame.face is not None)),
            sum(point.x for point in points) / count,
            sum(point.y for point in points) / count,
            sum(point.z for point in points) / count,
            float(duration),
        ]


class SharedMlFeatureExtractor:
    """Uses the ML pipeline's own preprocessing code (single source of truth)."""

    def __init__(self, ml_src_path: Path) -> None:
        if not ml_src_path.is_dir():
            raise FeatureExtractionUnavailableError(
                f"ML_SRC_PATH is not a directory: {ml_src_path}"
            )
        path = str(ml_src_path)
        if path not in sys.path:
            sys.path.insert(0, path)
        try:
            from tsl_ml.adapters.live import from_landmark_frames
            from tsl_ml.features.temporal import default_feature_spec, extract_features
        except ImportError as exc:
            raise FeatureExtractionUnavailableError(
                "the shared ML package could not be imported from ML_SRC_PATH"
            ) from exc

        self._from_landmark_frames = from_landmark_frames
        self._extract_features = extract_features
        spec = default_feature_spec()
        self._spec = FeatureSpecMetadata(
            version=spec.version,
            dimension=spec.dimension,
            names=tuple(spec.names),
        )

    @property
    def spec(self) -> FeatureSpecMetadata:
        return self._spec

    def extract(self, frames: Sequence[LandmarkFrameMessage]) -> list[float]:
        messages = [frame.model_dump() for frame in frames]
        sequence = self._from_landmark_frames(messages)
        return [float(value) for value in self._extract_features(sequence)]


class PreprocessingService:
    """Registry of feature extractors keyed by feature-schema version."""

    def __init__(self, extractors: Sequence[FeatureExtractor] = ()) -> None:
        self._extractors: dict[str, FeatureExtractor] = {}
        for extractor in extractors:
            self.register(extractor)

    def register(self, extractor: FeatureExtractor) -> None:
        version = extractor.spec.version
        if version in self._extractors:
            raise ValueError(f"extractor already registered for {version}")
        self._extractors[version] = extractor

    def available_versions(self) -> list[str]:
        return sorted(self._extractors)

    def extractor_for(self, version: str) -> FeatureExtractor:
        extractor = self._extractors.get(version)
        if extractor is None:
            raise FeatureExtractionUnavailableError(
                f"no feature extractor registered for {version!r}; "
                f"available: {self.available_versions()}"
            )
        return extractor
