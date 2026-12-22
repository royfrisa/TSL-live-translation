"""Bounded temporal buffer tests."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from app.schemas.landmark_stream import LandmarkFrameMessage
from app.services.temporal_buffer import TemporalBuffer


def test_orders_frames_and_reports_readiness(frame_factory: Callable[..., LandmarkFrameMessage]) -> None:
    buffer = TemporalBuffer(min_frames=3, window_frames=5, max_frames=10)

    for sequence in range(3):
        assert buffer.add(frame_factory(sequence=sequence)) == "added"
        ready_expected = sequence >= 2
        assert buffer.ready() is ready_expected

    assert [frame.sequence for frame in buffer.snapshot()] == [0, 1, 2]
    assert buffer.last_sequence == 2


def test_window_returns_latest_frames(frame_factory: Callable[..., LandmarkFrameMessage]) -> None:
    buffer = TemporalBuffer(min_frames=1, window_frames=3, max_frames=10)

    for sequence in range(6):
        buffer.add(frame_factory(sequence=sequence))

    assert [frame.sequence for frame in buffer.snapshot()] == [3, 4, 5]


def test_duplicate_frames_are_reported(frame_factory: Callable[..., LandmarkFrameMessage]) -> None:
    buffer = TemporalBuffer(min_frames=1, window_frames=4)
    buffer.add(frame_factory(sequence=7))

    assert buffer.add(frame_factory(sequence=7)) == "duplicate"
    assert buffer.size == 1


def test_out_of_order_frames_are_reported(frame_factory: Callable[..., LandmarkFrameMessage]) -> None:
    buffer = TemporalBuffer(min_frames=1, window_frames=4)
    buffer.add(frame_factory(sequence=7))

    assert buffer.add(frame_factory(sequence=6)) == "out_of_order"
    assert buffer.size == 1
    assert buffer.last_sequence == 7


def test_memory_is_bounded(frame_factory: Callable[..., LandmarkFrameMessage]) -> None:
    buffer = TemporalBuffer(min_frames=1, window_frames=4, max_frames=8)

    for sequence in range(40):
        buffer.add(frame_factory(sequence=sequence))

    assert buffer.size == 8
    assert [frame.sequence for frame in buffer.snapshot()] == [36, 37, 38, 39]


def test_reset_clears_state(frame_factory: Callable[..., LandmarkFrameMessage]) -> None:
    buffer = TemporalBuffer(min_frames=1, window_frames=4)
    buffer.add(frame_factory(sequence=3))

    buffer.reset()

    assert buffer.size == 0
    assert buffer.last_sequence is None
    assert buffer.ready() is False
    # A new stream starts from scratch.
    assert buffer.add(frame_factory(sequence=0)) == "added"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"min_frames": 0, "window_frames": 4},
        {"min_frames": 5, "window_frames": 4},
        {"min_frames": 1, "window_frames": 4, "max_frames": 3},
    ],
)
def test_invalid_configuration_is_rejected(kwargs: dict[str, int]) -> None:
    with pytest.raises(ValueError):
        TemporalBuffer(**kwargs)
