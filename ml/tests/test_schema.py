"""Canonical schema validation and JSONL round-trip tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tsl_ml.adapters.synthetic import generate_synthetic_samples
from tsl_ml.schema import (
    CanonicalSample,
    Frame,
    Hand,
    Landmark,
    SchemaValidationError,
    read_jsonl,
    validate_dataset,
    write_jsonl,
)


def sample() -> CanonicalSample:
    return generate_synthetic_samples()[0]


def test_valid_sample_round_trip() -> None:
    original = sample()
    restored = CanonicalSample.from_dict(json.loads(json.dumps(original.to_dict())))

    assert restored.to_dict() == original.to_dict()


def test_dataset_validation_counts() -> None:
    samples = generate_synthetic_samples()

    counts = validate_dataset(samples)

    assert counts["samples"] == len(samples)
    assert counts["frames"] == sum(len(s.sequence.frames) for s in samples)


@pytest.mark.parametrize("field", ["sample_id", "signer_id", "gloss_id"])
def test_empty_identifiers_are_rejected(field: str) -> None:
    item = sample()
    setattr(item, field, "  ")

    with pytest.raises(SchemaValidationError, match=field):
        item.validate()


def test_duplicate_sample_ids_are_rejected() -> None:
    item = sample()

    with pytest.raises(SchemaValidationError, match="duplicate sample_id"):
        validate_dataset([item, item])


def test_hand_must_have_21_landmarks() -> None:
    item = sample()
    frame = item.sequence.frames[0]
    hand = frame.hands[0]
    hand.landmarks = hand.landmarks[:20]
    hand.valid = hand.valid[:20]

    with pytest.raises(SchemaValidationError, match="21"):
        item.validate()


def test_validity_mask_must_match_landmarks() -> None:
    item = sample()
    item.sequence.frames[0].hands[0].valid = [True]

    with pytest.raises(SchemaValidationError, match="valid mask"):
        item.validate()


def test_non_finite_coordinates_are_rejected() -> None:
    item = sample()
    item.sequence.frames[0].hands[0].landmarks[0] = Landmark(x=float("nan"), y=0, z=0)

    with pytest.raises(SchemaValidationError, match="finite"):
        item.validate()


@pytest.mark.parametrize("handedness", ["Unknown", "left", ""])
def test_handedness_is_not_invented_or_coerced(handedness: str) -> None:
    item = sample()
    item.sequence.frames[0].hands[0].handedness = handedness

    with pytest.raises(SchemaValidationError, match="handedness"):
        item.validate()


def test_frame_indices_must_increase() -> None:
    item = sample()
    frames = item.sequence.frames
    frames[1].frame_index = frames[0].frame_index

    with pytest.raises(SchemaValidationError, match="strictly increasing"):
        item.validate()


def test_timestamps_must_not_decrease() -> None:
    item = sample()
    frames = item.sequence.frames
    frames[0].timestamp_ms = 100
    frames[1].timestamp_ms = 50

    with pytest.raises(SchemaValidationError, match="non-decreasing"):
        item.validate()


def test_empty_sequence_is_rejected() -> None:
    item = sample()
    item.sequence.frames = []

    with pytest.raises(SchemaValidationError, match="at least one frame"):
        item.validate()


def test_jsonl_round_trip(tmp_path: Path) -> None:
    samples = generate_synthetic_samples()
    path = tmp_path / "samples.jsonl"

    written = write_jsonl(path, samples)

    assert written == len(samples)
    assert list(read_jsonl(path)) == samples


def test_invalid_jsonl_line_reports_location(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text('{"schema_version": "tsl-ml-sample-1"}\n', encoding="utf-8")

    with pytest.raises(SchemaValidationError, match=r"bad.jsonl:1"):
        list(read_jsonl(path))


def test_frame_with_too_many_hands_is_rejected() -> None:
    item = sample()
    frame: Frame = item.sequence.frames[0]
    hand: Hand = frame.hands[0]
    frame.hands = [hand, hand, hand]

    with pytest.raises(SchemaValidationError, match="too many hands"):
        item.validate()
