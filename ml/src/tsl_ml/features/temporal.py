"""Temporal feature extraction for isolated-sign baselines.

Design notes:
- Features are computed in plain Python and are deterministic.
- Absent hands/pose contribute ``0.0`` numeric values, always paired with a
  presence flag so the original missingness is recoverable. This is the only
  imputation performed ("zero fill + presence indicator").
- Only finite landmark coordinates are used; invalid points are treated as
  missing, never propagated as NaN.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence

from tsl_ml.schema import CanonicalSample, CanonicalSequence, Frame, Hand, Landmark, Pose

FEATURE_VERSION = "tsl-features-1"
HAND_SLOTS = ("left", "right")
LEFT_WRIST = 15
RIGHT_WRIST = 16
LEFT_ELBOW = 13
RIGHT_ELBOW = 14
LEFT_SHOULDER = 11
RIGHT_SHOULDER = 12
MAX_SEQUENCE_LENGTH = 64


@dataclass(frozen=True)
class FeatureSpec:
    version: str
    names: tuple[str, ...]

    @property
    def dimension(self) -> int:
        return len(self.names)


def _is_usable(landmark: Landmark | None) -> bool:
    return landmark is not None and all(
        math.isfinite(value) for value in (landmark.x, landmark.y, landmark.z)
    )


def _distance(a: Landmark, b: Landmark) -> float:
    return math.dist((a.x, a.y, a.z), (b.x, b.y, b.z))


def _angle(a: Landmark, vertex: Landmark, b: Landmark) -> float:
    vector_a = (a.x - vertex.x, a.y - vertex.y, a.z - vertex.z)
    vector_b = (b.x - vertex.x, b.y - vertex.y, b.z - vertex.z)
    norm_a = math.sqrt(sum(component * component for component in vector_a))
    norm_b = math.sqrt(sum(component * component for component in vector_b))
    if norm_a <= 1e-9 or norm_b <= 1e-9:
        return 0.0
    cosine = sum(x * y for x, y in zip(vector_a, vector_b)) / (norm_a * norm_b)
    return math.acos(max(-1.0, min(1.0, cosine)))


def _hand_for_slot(frame: Frame, slot: str) -> Hand | None:
    label = "Left" if slot == "left" else "Right"
    return next((hand for hand in frame.hands if hand.handedness == label), None)


def _centroid(hand: Hand) -> tuple[float, float, float] | None:
    usable = [landmark for landmark in hand.landmarks if _is_usable(landmark)]
    if not usable:
        return None
    return (
        sum(landmark.x for landmark in usable) / len(usable),
        sum(landmark.y for landmark in usable) / len(usable),
        sum(landmark.z for landmark in usable) / len(usable),
    )


def _spread(hand: Hand, centroid: tuple[float, float, float]) -> float:
    usable = [landmark for landmark in hand.landmarks if _is_usable(landmark)]
    if not usable:
        return 0.0
    center = Landmark(x=centroid[0], y=centroid[1], z=centroid[2])
    return sum(_distance(landmark, center) for landmark in usable) / len(usable)


def _pose_point(pose: Pose | None, index: int) -> Landmark | None:
    if pose is None or index >= len(pose.landmarks):
        return None
    if index < len(pose.valid) and not pose.valid[index]:
        return None
    landmark = pose.landmarks[index]
    return landmark if _is_usable(landmark) else None


FRAME_FEATURE_NAMES: tuple[str, ...] = tuple(
    name
    for slot in HAND_SLOTS
    for name in (
        f"{slot}_hand_present",
        f"{slot}_centroid_x",
        f"{slot}_centroid_y",
        f"{slot}_centroid_z",
        f"{slot}_spread",
        f"{slot}_wrist_x",
        f"{slot}_wrist_y",
        f"{slot}_wrist_z",
    )
) + (
    "pose_present",
    "left_wrist_rel_x",
    "left_wrist_rel_y",
    "left_wrist_rel_z",
    "right_wrist_rel_x",
    "right_wrist_rel_y",
    "right_wrist_rel_z",
    "shoulder_width",
    "left_elbow_angle",
    "right_elbow_angle",
)

TEMPORAL_FEATURE_NAMES: tuple[str, ...] = (
    "duration_ms",
    "frame_count",
    "left_hand_velocity",
    "right_hand_velocity",
    "pose_velocity",
)

AGGREGATED_NAMES: tuple[str, ...] = tuple(
    f"{name}_{statistic}" for name in FRAME_FEATURE_NAMES for statistic in ("mean", "std")
) + TEMPORAL_FEATURE_NAMES


def default_feature_spec() -> FeatureSpec:
    return FeatureSpec(version=FEATURE_VERSION, names=AGGREGATED_NAMES)


def _frame_features(frame: Frame) -> list[float]:
    values: list[float] = []
    for slot in HAND_SLOTS:
        hand = _hand_for_slot(frame, slot)
        centroid = _centroid(hand) if hand is not None else None
        values.append(1.0 if hand is not None else 0.0)
        if centroid is None:
            values.extend([0.0, 0.0, 0.0, 0.0])
        else:
            values.extend([centroid[0], centroid[1], centroid[2], _spread(hand, centroid)])
        wrist = hand.landmarks[0] if hand is not None and hand.landmarks else None
        if _is_usable(wrist):
            values.extend([wrist.x, wrist.y, wrist.z])  # type: ignore[union-attr]
        else:
            values.extend([0.0, 0.0, 0.0])

    pose = frame.pose
    values.append(1.0 if pose is not None else 0.0)
    left_shoulder = _pose_point(pose, LEFT_SHOULDER)
    right_shoulder = _pose_point(pose, RIGHT_SHOULDER)
    center: tuple[float, float] | None = None
    if left_shoulder is not None and right_shoulder is not None:
        center = (
            (left_shoulder.x + right_shoulder.x) / 2,
            (left_shoulder.y + right_shoulder.y) / 2,
        )
    for wrist_index in (LEFT_WRIST, RIGHT_WRIST):
        wrist = _pose_point(pose, wrist_index)
        if wrist is None or center is None:
            values.extend([0.0, 0.0, 0.0])
        else:
            values.extend([wrist.x - center[0], wrist.y - center[1], wrist.z])
    values.append(
        _distance(left_shoulder, right_shoulder)
        if left_shoulder is not None and right_shoulder is not None
        else 0.0
    )
    for elbow_index, wrist_index in ((LEFT_ELBOW, LEFT_WRIST), (RIGHT_ELBOW, RIGHT_WRIST)):
        shoulder = _pose_point(pose, LEFT_SHOULDER if elbow_index == LEFT_ELBOW else RIGHT_SHOULDER)
        elbow = _pose_point(pose, elbow_index)
        wrist = _pose_point(pose, wrist_index)
        values.append(
            _angle(shoulder, elbow, wrist)
            if shoulder is not None and elbow is not None and wrist is not None
            else 0.0
        )
    return values


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _std(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = _mean(values)
    return math.sqrt(sum((value - mean) ** 2 for value in values) / len(values))


def _velocity(positions: list[tuple[float, float, float]], duration_ms: float) -> float:
    if len(positions) < 2 or duration_ms <= 0:
        return 0.0
    path = sum(
        math.dist(previous, current) for previous, current in zip(positions, positions[1:])
    )
    return path / duration_ms


def extract_features(
    sequence: CanonicalSequence,
    *,
    max_length: int = MAX_SEQUENCE_LENGTH,
) -> list[float]:
    """Return a fixed-length, finite feature vector for one sequence."""

    frames = sequence.frames[:max_length]
    if not frames:
        raise ValueError("cannot extract features from an empty sequence")

    per_frame = [_frame_features(frame) for frame in frames]
    columns = list(zip(*per_frame))
    aggregated: list[float] = []
    for column in columns:
        aggregated.append(_mean(column))
        aggregated.append(_std(column))

    first_timestamp = frames[0].timestamp_ms
    last_timestamp = frames[-1].timestamp_ms
    duration = (
        float(last_timestamp - first_timestamp)
        if first_timestamp is not None and last_timestamp is not None
        else 0.0
    )

    def slot_positions(slot: str) -> list[tuple[float, float, float]]:
        positions = []
        for frame in frames:
            hand = _hand_for_slot(frame, slot)
            centroid = _centroid(hand) if hand is not None else None
            if centroid is not None:
                positions.append(centroid)
        return positions

    pose_positions: list[tuple[float, float, float]] = []
    for frame in frames:
        pose = frame.pose
        left = _pose_point(pose, LEFT_WRIST)
        right = _pose_point(pose, RIGHT_WRIST)
        if left is not None and right is not None:
            pose_positions.append(
                ((left.x + right.x) / 2, (left.y + right.y) / 2, (left.z + right.z) / 2)
            )

    aggregated.extend(
        [
            duration,
            float(len(frames)),
            _velocity(slot_positions("left"), duration),
            _velocity(slot_positions("right"), duration),
            _velocity(pose_positions, duration),
        ]
    )

    spec = default_feature_spec()
    if len(aggregated) != spec.dimension:
        raise AssertionError(
            f"feature dimension mismatch: {len(aggregated)} != {spec.dimension}"
        )
    return [value if math.isfinite(value) else 0.0 for value in aggregated]


def feature_matrix(
    samples: Iterable[CanonicalSample],
    *,
    max_length: int = MAX_SEQUENCE_LENGTH,
) -> tuple[list[list[float]], list[str]]:
    """Return (X, y) for a collection of labelled samples."""

    rows: list[list[float]] = []
    labels: list[str] = []
    for sample in samples:
        rows.append(extract_features(sample.sequence, max_length=max_length))
        labels.append(sample.gloss_id)
    return rows, labels
