"""Temporal feature extraction tests."""

from __future__ import annotations

import math

import pytest

from tsl_ml.adapters.synthetic import SyntheticConfig, generate_synthetic_samples
from tsl_ml.features.temporal import default_feature_spec, extract_features, feature_matrix


def sample():
    return generate_synthetic_samples()[0]


def test_dimension_matches_spec_and_names_are_unique() -> None:
    spec = default_feature_spec()
    vector = extract_features(sample().sequence)

    assert len(vector) == spec.dimension
    assert len(set(spec.names)) == spec.dimension


def test_features_are_finite_numbers() -> None:
    vector = extract_features(sample().sequence)

    assert all(isinstance(value, float) and math.isfinite(value) for value in vector)


def test_extraction_is_deterministic() -> None:
    sequence = sample().sequence

    assert extract_features(sequence) == extract_features(sequence)


def test_missing_hands_set_presence_to_zero() -> None:
    item = sample()
    for frame in item.sequence.frames:
        frame.hands = []
    spec = default_feature_spec()

    vector = extract_features(item.sequence)

    assert vector[spec.names.index("left_hand_present_mean")] == 0.0
    assert vector[spec.names.index("right_hand_present_mean")] == 0.0


def test_present_hands_set_presence_to_one() -> None:
    item = sample()
    spec = default_feature_spec()

    vector = extract_features(item.sequence)

    assert vector[spec.names.index("left_hand_present_mean")] == 1.0
    assert vector[spec.names.index("right_hand_present_mean")] == 1.0


def test_max_length_limits_used_frames() -> None:
    item = sample()
    spec = default_feature_spec()
    assert len(item.sequence.frames) > 5

    vector = extract_features(item.sequence, max_length=5)

    assert vector[spec.names.index("frame_count")] == 5.0


def test_duration_is_derived_from_timestamps() -> None:
    item = sample()
    spec = default_feature_spec()
    frames = item.sequence.frames[:3]
    frames[0].timestamp_ms = 100
    frames[1].timestamp_ms = 150
    frames[2].timestamp_ms = 250
    item.sequence.frames = frames

    vector = extract_features(item.sequence)

    assert vector[spec.names.index("duration_ms")] == 150.0


def test_empty_sequence_is_rejected() -> None:
    item = sample()
    item.sequence.frames = []

    with pytest.raises(ValueError, match="empty"):
        extract_features(item.sequence)


def test_feature_matrix_returns_rows_and_labels() -> None:
    samples = generate_synthetic_samples(SyntheticConfig(signers=2, glosses=2, samples_per_signer=1))

    X, y = feature_matrix(samples)

    assert len(X) == len(y) == len(samples)
    assert y == [s.gloss_id for s in samples]
    assert all(len(row) == default_feature_spec().dimension for row in X)
