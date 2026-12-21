"""Adapter for the live browser contract (landmark_frame v1.0).

The browser already enforces the wire contract; this adapter only converts it
into the canonical ML representation, preserving coordinate spaces, confidence
values, and explicit missingness.
"""

from __future__ import annotations

from typing import Any, Mapping

from tsl_ml.schema import (
    CanonicalSequence,
    CoordinateSpace,
    Face,
    Frame,
    Hand,
    Landmark,
    Pose,
    SchemaValidationError,
)

RAW_PREPROCESSING_VERSION = "raw"


def _to_landmark(point: Mapping[str, Any], path: str) -> Landmark:
    try:
        landmark = Landmark(
            x=float(point["x"]),
            y=float(point["y"]),
            z=float(point["z"]),
            visibility=None if point.get("visibility") is None else float(point["visibility"]),
            presence=None if point.get("presence") is None else float(point["presence"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise SchemaValidationError(f"{path} is not a valid landmark: {exc}") from exc
    landmark.validate(path)
    return landmark


def _to_landmarks(points: list[Mapping[str, Any]], path: str) -> list[Landmark]:
    return [_to_landmark(point, f"{path}[{index}]") for index, point in enumerate(points)]


def from_landmark_frame(
    message: Mapping[str, Any],
    *,
    preprocessing_version: str = RAW_PREPROCESSING_VERSION,
) -> CanonicalSequence:
    """Convert one validated ``landmark_frame`` message into a 1-frame sequence."""

    hands: list[Hand] = []
    for hand_index, hand in enumerate(message.get("hands", [])):
        world = hand.get("world_landmarks")
        landmarks = _to_landmarks(hand["landmarks"], f"hands[{hand_index}].landmarks")
        hands.append(
            Hand(
                handedness=hand.get("handedness", {}).get("label"),
                handedness_score=hand.get("handedness", {}).get("score"),
                landmarks=landmarks,
                world_landmarks=None
                if world is None
                else _to_landmarks(world, f"hands[{hand_index}].world_landmarks"),
                valid=[True] * len(landmarks),
            )
        )

    pose_data = message.get("pose")
    pose = None
    if pose_data is not None:
        pose_landmarks = _to_landmarks(pose_data["landmarks"], "pose.landmarks")
        world = pose_data.get("world_landmarks")
        pose = Pose(
            landmarks=pose_landmarks,
            world_landmarks=None
            if world is None
            else _to_landmarks(world, "pose.world_landmarks"),
            valid=[True] * len(pose_landmarks),
        )

    face_data = message.get("face")
    face = None
    if face_data is not None:
        raw_landmarks = face_data.get("landmarks")
        face = Face(
            landmarks=None
            if raw_landmarks is None
            else _to_landmarks(raw_landmarks, "face.landmarks"),
            blendshapes={
                str(item["category_name"]): float(item["score"])
                for item in face_data.get("blendshapes", [])
            },
        )

    timestamp = message.get("captured_at_ms")
    sequence = CanonicalSequence(
        frames=[
            Frame(
                frame_index=int(message.get("sequence", 0)),
                timestamp_ms=None if timestamp is None else int(timestamp),
                hands=hands,
                pose=pose,
                face=face,
            )
        ],
        coordinate_space=CoordinateSpace(normalized="image-normalized", world="metric-model-space"),
        preprocessing_version=preprocessing_version,
    )
    sequence.validate()
    return sequence


def from_landmark_frames(
    messages: list[Mapping[str, Any]],
    *,
    preprocessing_version: str = RAW_PREPROCESSING_VERSION,
) -> CanonicalSequence:
    """Merge several messages into one sequence, re-indexing frames 0..n-1."""

    frames: list[Frame] = []
    coordinate_space = CoordinateSpace(normalized="image-normalized", world="metric-model-space")
    for index, message in enumerate(messages):
        part = from_landmark_frame(message, preprocessing_version=preprocessing_version)
        frame = part.frames[0]
        frame.frame_index = index
        frames.append(frame)
        coordinate_space = part.coordinate_space

    sequence = CanonicalSequence(
        frames=frames,
        coordinate_space=coordinate_space,
        preprocessing_version=preprocessing_version,
    )
    sequence.validate()
    return sequence
