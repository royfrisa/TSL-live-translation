"""Shoulder-centred normalization.

Only *normalized image* landmarks are transformed; metric world landmarks are
left untouched (they are already in a metric space and must not be mixed with
image-space scaling). Frames without two usable shoulders are left unchanged
and counted in the report rather than silently scaled by a guessed value.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from tsl_ml.schema import CanonicalSequence, Frame, Landmark

NORMALIZATION_VERSION = "tsl-preprocess-1"
LEFT_SHOULDER = 11
RIGHT_SHOULDER = 12


@dataclass(frozen=True)
class NormalizationReport:
    strategy: str
    frames_total: int
    frames_normalized: int
    frames_skipped: int


def _usable(landmark: Landmark | None, valid: bool) -> bool:
    return (
        valid
        and landmark is not None
        and all(math.isfinite(value) for value in (landmark.x, landmark.y, landmark.z))
    )


def _transform(landmark: Landmark, center_x: float, center_y: float, scale: float) -> Landmark:
    return replace(
        landmark,
        x=(landmark.x - center_x) / scale,
        y=(landmark.y - center_y) / scale,
        z=landmark.z / scale,
    )


def _normalize_frame(frame: Frame) -> Frame | None:
    pose = frame.pose
    if pose is None:
        return None
    if len(pose.landmarks) <= RIGHT_SHOULDER or len(pose.valid) <= RIGHT_SHOULDER:
        return None
    left = pose.landmarks[LEFT_SHOULDER]
    right = pose.landmarks[RIGHT_SHOULDER]
    if not (_usable(left, pose.valid[LEFT_SHOULDER]) and _usable(right, pose.valid[RIGHT_SHOULDER])):
        return None

    center_x = (left.x + right.x) / 2
    center_y = (left.y + right.y) / 2
    scale = math.hypot(left.x - right.x, left.y - right.y)
    if not math.isfinite(scale) or scale <= 1e-6:
        return None

    hands = [
        replace(
            hand,
            landmarks=[_transform(point, center_x, center_y, scale) for point in hand.landmarks],
        )
        for hand in frame.hands
    ]
    pose_landmarks = [_transform(point, center_x, center_y, scale) for point in pose.landmarks]
    face = frame.face
    if face is not None and face.landmarks is not None:
        face = replace(
            face,
            landmarks=[_transform(point, center_x, center_y, scale) for point in face.landmarks],
        )

    return replace(
        frame,
        hands=hands,
        pose=replace(pose, landmarks=pose_landmarks),
        face=face,
    )


def normalize_sequence(
    sequence: CanonicalSequence,
    *,
    strategy: str = "shoulder_center",
) -> tuple[CanonicalSequence, NormalizationReport]:
    """Return a normalized copy of ``sequence`` plus a coverage report."""

    if strategy != "shoulder_center":
        raise ValueError(f"unsupported normalization strategy: {strategy}")

    normalized_frames = []
    frames_normalized = 0
    for frame in sequence.frames:
        normalized = _normalize_frame(frame)
        if normalized is None:
            normalized_frames.append(frame)
        else:
            normalized_frames.append(normalized)
            frames_normalized += 1

    result = CanonicalSequence(
        frames=normalized_frames,
        coordinate_space=sequence.coordinate_space,
        preprocessing_version=NORMALIZATION_VERSION,
    )
    result.validate()
    return result, NormalizationReport(
        strategy=strategy,
        frames_total=len(sequence.frames),
        frames_normalized=frames_normalized,
        frames_skipped=len(sequence.frames) - frames_normalized,
    )
