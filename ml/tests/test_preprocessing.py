"""Preprocessing: normalization and temporal alignment."""

from __future__ import annotations

import pytest

from tsl_ml.adapters.synthetic import generate_synthetic_samples
from tsl_ml.preprocessing.normalize import NORMALIZATION_VERSION, normalize_sequence
from tsl_ml.preprocessing.sequences import pad_or_truncate, uniform_indices
from tsl_ml.schema import Landmark


def sample():
    return generate_synthetic_samples()[0]


def test_shoulder_center_normalization_centers_and_scales() -> None:
    item = sample()
    sequence = item.sequence
    # Give every frame a valid shoulder pair so normalization applies throughout.
    for frame in sequence.frames:
        frame.pose.landmarks[11] = Landmark(x=0.4, y=0.5, z=0.0, visibility=0.9)
        frame.pose.landmarks[12] = Landmark(x=0.6, y=0.5, z=0.0, visibility=0.9)
        frame.pose.valid[11] = frame.pose.valid[12] = True

    normalized, report = normalize_sequence(sequence)

    assert report.frames_normalized == len(sequence.frames)
    assert report.frames_skipped == 0
    first = normalized.frames[0].pose.landmarks
    assert first[11].x == pytest.approx(-0.5)
    assert first[12].x == pytest.approx(0.5)
    assert normalized.preprocessing_version == NORMALIZATION_VERSION


def test_world_landmarks_are_not_scaled() -> None:
    item = sample()
    world = item.sequence.frames[0].hands[0].world_landmarks
    if world is None:
        item.sequence.frames[0].hands[0].world_landmarks = [
            Landmark(x=1.0, y=2.0, z=3.0) for _ in range(21)
        ]
        expected = (1.0, 2.0, 3.0)
    else:
        expected = (world[0].x, world[0].y, world[0].z)

    normalized, _ = normalize_sequence(item.sequence)

    first_world = normalized.frames[0].hands[0].world_landmarks[0]
    assert (first_world.x, first_world.y, first_world.z) == expected


def test_zero_shoulder_width_is_skipped() -> None:
    # Synthetic pose has identical shoulders, so the scale is zero.
    _, report = normalize_sequence(sample().sequence)

    assert report.frames_normalized == 0
    assert report.frames_skipped == report.frames_total


def test_frames_without_pose_are_skipped_not_scaled() -> None:
    item = sample()
    for frame in item.sequence.frames:
        frame.pose = None
    original = item.sequence.frames[0].hands[0].landmarks[0]

    normalized, report = normalize_sequence(item.sequence)

    assert report.frames_normalized == 0
    assert report.frames_skipped == len(item.sequence.frames)
    assert normalized.frames[0].hands[0].landmarks[0].x == original.x


def test_unsupported_strategy_is_rejected() -> None:
    with pytest.raises(ValueError, match="unsupported"):
        normalize_sequence(sample().sequence, strategy="magic")


def test_uniform_indices_keep_first_and_last() -> None:
    indices = uniform_indices(100, 10)

    assert indices[0] == 0
    assert indices[-1] == 99
    assert len(indices) == 10
    assert indices == sorted(indices)


def test_uniform_indices_identity_when_target_is_larger() -> None:
    assert uniform_indices(5, 8) == [0, 1, 2, 3, 4]


def test_padding_is_masked() -> None:
    frames = sample().sequence.frames[:5]

    batch = pad_or_truncate(frames, 8)

    assert len(batch.frames) == 8
    assert batch.frame_mask == (True,) * 5 + (False,) * 3
    assert batch.frames[5] is None
    assert batch.truncated is False
    assert batch.original_length == 5


def test_truncation_keeps_first_and_last_frame() -> None:
    frames = sample().sequence.frames
    assert len(frames) >= 3

    batch = pad_or_truncate(frames, 3)

    assert batch.truncated is True
    assert batch.frames[0] is frames[0]
    assert batch.frames[-1] is frames[-1]
    assert all(batch.frame_mask)


def test_tail_truncation_strategy() -> None:
    frames = sample().sequence.frames

    batch = pad_or_truncate(frames, 2, strategy="tail")

    assert batch.frames == (frames[-2], frames[-1])


@pytest.mark.parametrize("max_length", [0, -1])
def test_invalid_max_length_is_rejected(max_length: int) -> None:
    with pytest.raises(ValueError, match="max_length"):
        pad_or_truncate(sample().sequence.frames, max_length)


def test_empty_sequence_cannot_be_aligned() -> None:
    with pytest.raises(ValueError, match="empty"):
        pad_or_truncate([], 4)


def test_alignment_is_deterministic() -> None:
    frames = sample().sequence.frames

    first = pad_or_truncate(frames, 6)
    second = pad_or_truncate(frames, 6)

    assert first.frame_mask == second.frame_mask
    assert [None if f is None else f.frame_index for f in first.frames] == [
        None if f is None else f.frame_index for f in second.frames
    ]
