"""Canonical ML sample format (versioned).

Independent of both the raw source dataset and the WebSocket transport so that
different data sources can feed the same training pipeline.

Design rules:
- Normalized and world coordinates stay in separate fields.
- Missing features are explicit: absent hands/pose/face are ``None``/empty and
  per-landmark validity is tracked in ``valid`` masks.
- Nothing is imputed here. Imputation belongs to feature extraction and must be
  documented together with the retained presence information.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator, Literal

SCHEMA_VERSION = "tsl-ml-sample-1"
HAND_LANDMARK_COUNT = 21
POSE_LANDMARK_COUNT = 33
MAX_HANDS = 2

HandednessLabel = Literal["Left", "Right"]


class SchemaValidationError(ValueError):
    """Raised when a canonical sample is malformed."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SchemaValidationError(message)


def _is_finite_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


@dataclass(frozen=True)
class Landmark:
    x: float
    y: float
    z: float
    visibility: float | None = None
    presence: float | None = None

    def validate(self, path: str = "landmark") -> None:
        for name in ("x", "y", "z"):
            _require(_is_finite_number(getattr(self, name)), f"{path}.{name} must be finite")
        for name in ("visibility", "presence"):
            value = getattr(self, name)
            _require(
                value is None or (_is_finite_number(value) and 0.0 <= float(value) <= 1.0),
                f"{path}.{name} must be null or in [0, 1]",
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "x": self.x,
            "y": self.y,
            "z": self.z,
            "visibility": self.visibility,
            "presence": self.presence,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Landmark":
        return cls(
            x=data["x"],
            y=data["y"],
            z=data["z"],
            visibility=data.get("visibility"),
            presence=data.get("presence"),
        )


def _landmarks_to_dict(landmarks: list[Landmark]) -> list[dict[str, Any]]:
    return [landmark.to_dict() for landmark in landmarks]


def _landmarks_from_dict(items: list[dict[str, Any]]) -> list[Landmark]:
    return [Landmark.from_dict(item) for item in items]


@dataclass
class Hand:
    handedness: str | None
    handedness_score: float | None
    landmarks: list[Landmark]
    world_landmarks: list[Landmark] | None = None
    valid: list[bool] = field(default_factory=list)

    def validate(self, path: str = "hand") -> None:
        _require(
            self.handedness is None or self.handedness in ("Left", "Right"),
            f"{path}.handedness must be null, 'Left', or 'Right' (not inferred)",
        )
        _require(
            self.handedness_score is None
            or (_is_finite_number(self.handedness_score) and 0 <= self.handedness_score <= 1),
            f"{path}.handedness_score must be null or in [0, 1]",
        )
        _require(
            len(self.landmarks) == HAND_LANDMARK_COUNT,
            f"{path}.landmarks must contain {HAND_LANDMARK_COUNT} points",
        )
        for index, landmark in enumerate(self.landmarks):
            landmark.validate(f"{path}.landmarks[{index}]")
        if self.world_landmarks is not None:
            _require(
                len(self.world_landmarks) == HAND_LANDMARK_COUNT,
                f"{path}.world_landmarks must contain {HAND_LANDMARK_COUNT} points",
            )
            for index, landmark in enumerate(self.world_landmarks):
                landmark.validate(f"{path}.world_landmarks[{index}]")
        _require(
            len(self.valid) == len(self.landmarks),
            f"{path}.valid mask must match the landmark count",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "handedness": self.handedness,
            "handedness_score": self.handedness_score,
            "landmarks": _landmarks_to_dict(self.landmarks),
            "world_landmarks": None
            if self.world_landmarks is None
            else _landmarks_to_dict(self.world_landmarks),
            "valid": list(self.valid),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Hand":
        world = data.get("world_landmarks")
        return cls(
            handedness=data.get("handedness"),
            handedness_score=data.get("handedness_score"),
            landmarks=_landmarks_from_dict(data["landmarks"]),
            world_landmarks=None if world is None else _landmarks_from_dict(world),
            valid=list(data.get("valid", [])),
        )


@dataclass
class Pose:
    landmarks: list[Landmark]
    world_landmarks: list[Landmark] | None = None
    valid: list[bool] = field(default_factory=list)

    def validate(self, path: str = "pose") -> None:
        _require(
            len(self.landmarks) == POSE_LANDMARK_COUNT,
            f"{path}.landmarks must contain {POSE_LANDMARK_COUNT} points",
        )
        for index, landmark in enumerate(self.landmarks):
            landmark.validate(f"{path}.landmarks[{index}]")
        if self.world_landmarks is not None:
            _require(
                len(self.world_landmarks) == POSE_LANDMARK_COUNT,
                f"{path}.world_landmarks must contain {POSE_LANDMARK_COUNT} points",
            )
        _require(len(self.valid) == len(self.landmarks), f"{path}.valid mask mismatch")

    def to_dict(self) -> dict[str, Any]:
        return {
            "landmarks": _landmarks_to_dict(self.landmarks),
            "world_landmarks": None
            if self.world_landmarks is None
            else _landmarks_to_dict(self.world_landmarks),
            "valid": list(self.valid),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Pose":
        world = data.get("world_landmarks")
        return cls(
            landmarks=_landmarks_from_dict(data["landmarks"]),
            world_landmarks=None if world is None else _landmarks_from_dict(world),
            valid=list(data.get("valid", [])),
        )


@dataclass
class Face:
    landmarks: list[Landmark] | None = None
    blendshapes: dict[str, float] = field(default_factory=dict)

    def validate(self, path: str = "face") -> None:
        if self.landmarks is not None:
            for index, landmark in enumerate(self.landmarks):
                landmark.validate(f"{path}.landmarks[{index}]")
        for name, score in self.blendshapes.items():
            _require(isinstance(name, str) and name, f"{path}.blendshapes name must be non-empty")
            _require(
                _is_finite_number(score) and 0 <= score <= 1,
                f"{path}.blendshapes[{name}] must be in [0, 1]",
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "landmarks": None
            if self.landmarks is None
            else _landmarks_to_dict(self.landmarks),
            "blendshapes": dict(self.blendshapes),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Face":
        landmarks = data.get("landmarks")
        return cls(
            landmarks=None if landmarks is None else _landmarks_from_dict(landmarks),
            blendshapes=dict(data.get("blendshapes", {})),
        )


@dataclass
class Frame:
    frame_index: int
    timestamp_ms: int | None
    hands: list[Hand] = field(default_factory=list)
    pose: Pose | None = None
    face: Face | None = None

    def validate(self, path: str = "frame") -> None:
        _require(self.frame_index >= 0, f"{path}.frame_index must be >= 0")
        _require(
            self.timestamp_ms is None or self.timestamp_ms >= 0,
            f"{path}.timestamp_ms must be null or >= 0",
        )
        _require(len(self.hands) <= MAX_HANDS, f"{path} has too many hands")
        for index, hand in enumerate(self.hands):
            hand.validate(f"{path}.hands[{index}]")
        if self.pose is not None:
            self.pose.validate(f"{path}.pose")
        if self.face is not None:
            self.face.validate(f"{path}.face")

    def to_dict(self) -> dict[str, Any]:
        return {
            "frame_index": self.frame_index,
            "timestamp_ms": self.timestamp_ms,
            "hands": [hand.to_dict() for hand in self.hands],
            "pose": None if self.pose is None else self.pose.to_dict(),
            "face": None if self.face is None else self.face.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Frame":
        pose = data.get("pose")
        face = data.get("face")
        return cls(
            frame_index=data["frame_index"],
            timestamp_ms=data.get("timestamp_ms"),
            hands=[Hand.from_dict(item) for item in data.get("hands", [])],
            pose=None if pose is None else Pose.from_dict(pose),
            face=None if face is None else Face.from_dict(face),
        )


@dataclass(frozen=True)
class DatasetSource:
    name: str
    version: str | None = None
    source_url: str | None = None
    license: str | None = None

    def validate(self) -> None:
        _require(bool(self.name), "dataset.name must be non-empty")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "source_url": self.source_url,
            "license": self.license,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DatasetSource":
        return cls(
            name=data["name"],
            version=data.get("version"),
            source_url=data.get("source_url"),
            license=data.get("license"),
        )


@dataclass(frozen=True)
class CoordinateSpace:
    """Declares which coordinate spaces the sample carries (never merges them)."""

    normalized: str = "image-normalized"
    world: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"normalized": self.normalized, "world": self.world}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CoordinateSpace":
        return cls(normalized=data.get("normalized", "image-normalized"), world=data.get("world"))


@dataclass
class CanonicalSequence:
    frames: list[Frame]
    coordinate_space: CoordinateSpace
    preprocessing_version: str

    def validate(self) -> None:
        _require(bool(self.frames), "sequence must contain at least one frame")
        _require(bool(self.preprocessing_version), "preprocessing_version must be non-empty")
        previous_index = -1
        previous_timestamp: int | None = None
        for position, frame in enumerate(self.frames):
            frame.validate(f"frames[{position}]")
            _require(
                frame.frame_index > previous_index,
                "frame indices must be strictly increasing",
            )
            previous_index = frame.frame_index
            if frame.timestamp_ms is not None and previous_timestamp is not None:
                _require(
                    frame.timestamp_ms >= previous_timestamp,
                    "timestamps must be non-decreasing",
                )
            if frame.timestamp_ms is not None:
                previous_timestamp = frame.timestamp_ms

    def to_dict(self) -> dict[str, Any]:
        return {
            "frames": [frame.to_dict() for frame in self.frames],
            "coordinate_space": self.coordinate_space.to_dict(),
            "preprocessing_version": self.preprocessing_version,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CanonicalSequence":
        return cls(
            frames=[Frame.from_dict(item) for item in data["frames"]],
            coordinate_space=CoordinateSpace.from_dict(data.get("coordinate_space", {})),
            preprocessing_version=data["preprocessing_version"],
        )


@dataclass
class CanonicalSample:
    sample_id: str
    dataset: DatasetSource
    signer_id: str
    gloss_id: str
    sequence: CanonicalSequence
    session_id: str | None = None
    schema_version: str = SCHEMA_VERSION

    def validate(self) -> None:
        _require(self.schema_version == SCHEMA_VERSION, f"unsupported schema_version {self.schema_version!r}")
        for name, value in (
            ("sample_id", self.sample_id),
            ("signer_id", self.signer_id),
            ("gloss_id", self.gloss_id),
        ):
            _require(isinstance(value, str) and bool(value.strip()), f"{name} must be non-empty")
        self.dataset.validate()
        self.sequence.validate()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "sample_id": self.sample_id,
            "dataset": self.dataset.to_dict(),
            "signer_id": self.signer_id,
            "session_id": self.session_id,
            "gloss_id": self.gloss_id,
            "sequence": self.sequence.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CanonicalSample":
        return cls(
            sample_id=data["sample_id"],
            dataset=DatasetSource.from_dict(data["dataset"]),
            signer_id=data["signer_id"],
            gloss_id=data["gloss_id"],
            sequence=CanonicalSequence.from_dict(data["sequence"]),
            session_id=data.get("session_id"),
            schema_version=data.get("schema_version", SCHEMA_VERSION),
        )


def validate_dataset(samples: Iterable[CanonicalSample]) -> dict[str, int]:
    """Validate every sample and reject duplicate ids. Returns basic counts."""

    seen: set[str] = set()
    sample_count = 0
    frame_count = 0
    for sample in samples:
        sample.validate()
        _require(sample.sample_id not in seen, f"duplicate sample_id: {sample.sample_id}")
        seen.add(sample.sample_id)
        sample_count += 1
        frame_count += len(sample.sequence.frames)
    return {"samples": sample_count, "frames": frame_count}


def write_jsonl(path: Path, samples: Iterable[CanonicalSample]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with path.open("w", encoding="utf-8") as handle:
        for sample in samples:
            sample.validate()
            handle.write(json.dumps(sample.to_dict(), ensure_ascii=False) + "\n")
            written += 1
    return written


def read_jsonl(path: Path) -> Iterator[CanonicalSample]:
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                sample = CanonicalSample.from_dict(json.loads(line))
            except (json.JSONDecodeError, KeyError, TypeError) as exc:
                raise SchemaValidationError(f"{path}:{line_number}: {exc}") from exc
            sample.validate()
            yield sample
