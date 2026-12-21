"""Live-contract and synthetic adapter tests."""

from __future__ import annotations

import pytest

from tsl_ml.adapters.live import from_landmark_frame, from_landmark_frames
from tsl_ml.adapters.synthetic import SyntheticConfig, generate_synthetic_samples
from tsl_ml.schema import SchemaValidationError

POSE_COUNT = 33
HAND_COUNT = 21


def point(index: int, *, visibility: float | None = None) -> dict[str, object]:
    return {
        "x": 0.1 + index * 0.001,
        "y": 0.2 + index * 0.001,
        "z": -0.01,
        "visibility": visibility,
        "presence": None,
    }


def frame_message(**overrides: object) -> dict[str, object]:
    message: dict[str, object] = {
        "schema_version": "1.0",
        "type": "landmark_frame",
        "stream_id": "stream-demo-0001",
        "sequence": 3,
        "captured_at_ms": 1766300000000,
        "video": {"width": 1280, "height": 720},
        "detection": {"hand_count": 1, "pose_detected": True, "face_detected": False},
        "hands": [
            {
                "handedness": {"label": "Left", "score": 0.9},
                "landmarks": [point(i) for i in range(HAND_COUNT)],
                "world_landmarks": [point(i) for i in range(HAND_COUNT)],
            }
        ],
        "pose": {
            "landmarks": [point(i, visibility=0.8) for i in range(POSE_COUNT)],
            "world_landmarks": None,
        },
        "face": None,
    }
    message.update(overrides)
    return message


describe_live = "live landmark_frame adapter"


def test_live_frame_is_converted() -> None:
    sequence = from_landmark_frame(frame_message())

    assert len(sequence.frames) == 1
    frame = sequence.frames[0]
    assert frame.frame_index == 3
    assert frame.timestamp_ms == 1766300000000
    assert len(frame.hands) == 1
    assert frame.hands[0].handedness == "Left"
    assert frame.hands[0].handedness_score == 0.9
    assert frame.hands[0].world_landmarks is not None
    assert len(frame.pose.landmarks) == POSE_COUNT  # type: ignore[union-attr]
    assert frame.pose.landmarks[0].visibility == 0.8  # type: ignore[union-attr]
    assert sequence.coordinate_space.normalized == "image-normalized"
    assert sequence.coordinate_space.world == "metric-model-space"


def test_live_missing_confidence_stays_null() -> None:
    sequence = from_landmark_frame(frame_message())

    assert sequence.frames[0].pose.landmarks[0].presence is None  # type: ignore[union-attr]


def test_live_face_is_mapped_explicitly() -> None:
    message = frame_message(
        detection={"hand_count": 1, "pose_detected": True, "face_detected": True},
        face={
            "landmarks": None,
            "blendshapes": [
                {"category_name": "mouthSmileLeft", "score": 0.4},
                {"category_name": "eyeBlinkRight", "score": 0.1},
            ],
        },
    )

    sequence = from_landmark_frame(message)

    face = sequence.frames[0].face
    assert face is not None
    assert face.landmarks is None
    assert face.blendshapes == {"mouthSmileLeft": 0.4, "eyeBlinkRight": 0.1}


def test_live_invalid_landmark_is_rejected() -> None:
    message = frame_message()
    message["hands"][0]["landmarks"][0]["x"] = float("nan")  # type: ignore[index]

    with pytest.raises(SchemaValidationError, match="finite"):
        from_landmark_frame(message)


def test_live_multiple_messages_are_reindexed() -> None:
    sequence = from_landmark_frames([frame_message(), frame_message(), frame_message()])

    assert [frame.frame_index for frame in sequence.frames] == [0, 1, 2]


def test_synthetic_generation_is_deterministic() -> None:
    config = SyntheticConfig(signers=3, glosses=2, samples_per_signer=2, seed=5)

    first = generate_synthetic_samples(config)
    second = generate_synthetic_samples(config)

    assert [s.to_dict() for s in first] == [s.to_dict() for s in second]
    assert len(first) == 3 * 2 * 2


def test_synthetic_seed_changes_sequence_lengths() -> None:
    common = {"signers": 2, "glosses": 2, "samples_per_signer": 2}
    first = generate_synthetic_samples(SyntheticConfig(**common, seed=1))
    second = generate_synthetic_samples(SyntheticConfig(**common, seed=2))

    assert [len(s.sequence.frames) for s in first] != [len(s.sequence.frames) for s in second]


def test_synthetic_missing_hands_are_explicit() -> None:
    samples = generate_synthetic_samples(
        SyntheticConfig(signers=1, glosses=1, samples_per_signer=2, missing_hand_rate=1.0)
    )

    for item in samples:
        assert all(not frame.hands for frame in item.sequence.frames)
        item.validate()


def test_synthetic_signer_and_gloss_ids() -> None:
    samples = generate_synthetic_samples(
        SyntheticConfig(signers=2, glosses=3, samples_per_signer=1)
    )

    assert {s.signer_id for s in samples} == {"S01", "S02"}
    assert {s.gloss_id for s in samples} == {"G01", "G02", "G03"}
