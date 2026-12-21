"""Temporal alignment: deterministic padding and truncation with a frame mask."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tsl_ml.schema import Frame


@dataclass(frozen=True)
class FrameBatch:
    """Fixed-length frames plus an explicit mask (padded frames are None)."""

    frames: tuple[Frame | None, ...]
    frame_mask: tuple[bool, ...]
    original_length: int
    truncated: bool

    @property
    def max_length(self) -> int:
        return len(self.frames)

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_length": self.original_length,
            "truncated": self.truncated,
            "frame_mask": list(self.frame_mask),
            "frame_indices": [None if frame is None else frame.frame_index for frame in self.frames],
        }


def uniform_indices(length: int, target: int) -> list[int]:
    """Evenly spaced indices preserving the first and last frame."""

    if target >= length:
        return list(range(length))
    if target == 1:
        return [0]
    return [round(position * (length - 1) / (target - 1)) for position in range(target)]


def pad_or_truncate(
    frames: list[Frame],
    max_length: int,
    *,
    strategy: str = "uniform",
) -> FrameBatch:
    """Fit ``frames`` into ``max_length`` slots.

    - Longer sequences are truncated (uniform sampling keeps first/last).
    - Shorter sequences are padded with ``None`` and masked out.
    - Never fabricates frames.
    """

    if max_length < 1:
        raise ValueError("max_length must be >= 1")
    if not frames:
        raise ValueError("cannot align an empty sequence")

    truncated = len(frames) > max_length
    if truncated:
        if strategy == "uniform":
            selected = [frames[index] for index in uniform_indices(len(frames), max_length)]
        elif strategy == "tail":
            selected = frames[-max_length:]
        else:
            raise ValueError(f"unsupported truncation strategy: {strategy}")
    else:
        selected = list(frames)

    padding = max_length - len(selected)
    aligned: list[Frame | None] = selected + [None] * padding
    mask = [True] * len(selected) + [False] * padding
    return FrameBatch(
        frames=tuple(aligned),
        frame_mask=tuple(mask),
        original_length=len(frames),
        truncated=truncated,
    )
