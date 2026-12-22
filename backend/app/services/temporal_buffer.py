"""Bounded per-stream temporal buffer.

Keeps the most recent ordered landmark frames for one stream. Memory is bounded
by ``max_frames`` (a deque), sequences are strictly increasing, and duplicate or
out-of-order frames are reported instead of being mixed into the window.
"""

from __future__ import annotations

from collections import deque
from typing import Literal

from app.schemas.landmark_stream import LandmarkFrameMessage

AddResult = Literal["added", "duplicate", "out_of_order"]


class TemporalBuffer:
    def __init__(self, *, min_frames: int, window_frames: int, max_frames: int | None = None) -> None:
        if min_frames < 1:
            raise ValueError("min_frames must be >= 1")
        if window_frames < min_frames:
            raise ValueError("window_frames must be >= min_frames")
        limit = max_frames if max_frames is not None else window_frames
        if limit < window_frames:
            raise ValueError("max_frames must be >= window_frames")

        self._min_frames = min_frames
        self._window_frames = window_frames
        self._frames: deque[LandmarkFrameMessage] = deque(maxlen=limit)
        self._last_sequence: int | None = None

    @property
    def size(self) -> int:
        return len(self._frames)

    @property
    def last_sequence(self) -> int | None:
        return self._last_sequence

    def add(self, frame: LandmarkFrameMessage) -> AddResult:
        if self._last_sequence is not None:
            if frame.sequence == self._last_sequence:
                return "duplicate"
            if frame.sequence < self._last_sequence:
                return "out_of_order"
        self._last_sequence = frame.sequence
        self._frames.append(frame)
        return "added"

    def ready(self) -> bool:
        return len(self._frames) >= self._min_frames

    def snapshot(self) -> list[LandmarkFrameMessage]:
        """Most recent ``window_frames`` frames, oldest first."""
        frames = list(self._frames)
        return frames[-self._window_frames :]

    def reset(self) -> None:
        self._frames.clear()
        self._last_sequence = None
