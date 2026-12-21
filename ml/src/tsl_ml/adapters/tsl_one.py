"""TSL-ONE skeletal adapter.

The published TSL-ONE pose representation has 54 landmarks (head points plus
21 per hand and a neck point), but the index ordering per landmark is **not
published**. This adapter therefore refuses to guess: callers must pass a
verified ``TslOneLayout``. Head/neck points are deliberately not mapped to
pose or face landmarks because that correspondence is not defensible.

Source: https://tsl-one.github.io/ (skeletal data: TSL-ONE-Pose.7z in the
project's GitHub repository). Licensing is unresolved; see docs/DATASET_AUDIT.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from tsl_ml.schema import (
    CanonicalSample,
    CanonicalSequence,
    CoordinateSpace,
    DatasetSource,
    Frame,
    Hand,
    Landmark,
    SchemaValidationError,
)

TSL_ONE_LANDMARK_COUNT = 54


class UnverifiedLayoutError(ValueError):
    """Raised when no verified landmark layout has been supplied."""


@dataclass(frozen=True)
class TslOneLayout:
    """Index mapping verified against the actual TSL-ONE files.

    ``left_hand``/``right_hand`` list the 21 landmark indices for each hand in
    MediaPipe hand order. Everything not listed is head/neck and is ignored.
    """

    left_hand: tuple[int, ...]
    right_hand: tuple[int, ...]

    def validate(self) -> None:
        for name, indices in (("left_hand", self.left_hand), ("right_hand", self.right_hand)):
            if len(indices) != 21:
                raise SchemaValidationError(f"{name} must contain exactly 21 indices")
            if len(set(indices)) != 21:
                raise SchemaValidationError(f"{name} contains duplicate indices")
            if any(index < 0 or index >= TSL_ONE_LANDMARK_COUNT for index in indices):
                raise SchemaValidationError(f"{name} index out of range 0..{TSL_ONE_LANDMARK_COUNT - 1}")
        if set(self.left_hand) & set(self.right_hand):
            raise SchemaValidationError("left and right hand indices overlap")


def _to_landmark(values: Sequence[float]) -> tuple[Landmark | None, bool]:
    """Return (landmark, valid). Missing/invalid coordinates stay explicit."""

    if len(values) < 3:
        return None, False
    x, y, z = float(values[0]), float(values[1]), float(values[2])
    landmark = Landmark(x=x, y=y, z=z)
    try:
        landmark.validate()
    except SchemaValidationError:
        return None, False
    return landmark, True


def from_tsl_one_pose_array(
    array: Any,
    *,
    sample_id: str,
    signer_id: str,
    gloss_id: str,
    layout: TslOneLayout | None,
    dataset: DatasetSource,
    coordinate_space: CoordinateSpace,
    preprocessing_version: str = "raw",
    session_id: str | None = None,
    timestamps_ms: Sequence[int] | None = None,
) -> CanonicalSample:
    """Convert one ``(frames, 54, C)`` TSL-ONE pose array into a canonical sample.

    ``array`` is any numpy-like 3D array (duck-typed: ``len`` and indexing).
    ``layout`` must be verified against the real files; without it this raises
    ``UnverifiedLayoutError`` instead of inventing a correspondence.
    """

    if layout is None:
        raise UnverifiedLayoutError(
            "TSL-ONE landmark ordering is not published; supply a layout verified "
            "against the actual data before converting."
        )
    layout.validate()

    frames_raw = list(array)
    if not frames_raw:
        raise SchemaValidationError("TSL-ONE sample contains no frames")

    frames: list[Frame] = []
    for frame_index, frame_values in enumerate(frames_raw):
        if len(frame_values) != TSL_ONE_LANDMARK_COUNT:
            raise SchemaValidationError(
                f"frame {frame_index} has {len(frame_values)} landmarks, expected {TSL_ONE_LANDMARK_COUNT}"
            )

        hands: list[Hand] = []
        for handedness, indices in (
            ("Left", layout.left_hand),
            ("Right", layout.right_hand),
        ):
            landmarks: list[Landmark] = []
            valid: list[bool] = []
            for index in indices:
                landmark, is_valid = _to_landmark(frame_values[index])
                landmarks.append(landmark if landmark is not None else Landmark(x=0.0, y=0.0, z=0.0))
                valid.append(is_valid)
            # Keep only hands with at least one usable point; validity per point
            # records which ones were missing (never imputed silently).
            if any(valid):
                hands.append(
                    Hand(
                        handedness=handedness,
                        handedness_score=None,
                        landmarks=landmarks,
                        world_landmarks=None,
                        valid=valid,
                    )
                )

        timestamp = None if timestamps_ms is None else int(timestamps_ms[frame_index])
        frames.append(Frame(frame_index=frame_index, timestamp_ms=timestamp, hands=hands))

    sample = CanonicalSample(
        sample_id=sample_id,
        dataset=dataset,
        signer_id=signer_id,
        session_id=session_id,
        gloss_id=gloss_id,
        sequence=CanonicalSequence(
            frames=frames,
            coordinate_space=coordinate_space,
            preprocessing_version=preprocessing_version,
        ),
    )
    sample.validate()
    return sample
