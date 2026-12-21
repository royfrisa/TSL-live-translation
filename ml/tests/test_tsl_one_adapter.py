"""TSL-ONE adapter: refuses to invent a landmark layout."""

from __future__ import annotations

import pytest

from tsl_ml.adapters.tsl_one import (
    TslOneLayout,
    UnverifiedLayoutError,
    from_tsl_one_pose_array,
)
from tsl_ml.schema import CoordinateSpace, DatasetSource, SchemaValidationError

np = pytest.importorskip("numpy")

DATASET = DatasetSource(name="tsl-one", version="unpublished", license="UNRESOLVED")
SPACE = CoordinateSpace(normalized="unknown", world=None)
LAYOUT = TslOneLayout(left_hand=tuple(range(0, 21)), right_hand=tuple(range(21, 42)))


def make_array(frames: int = 2, value: float = 0.5, nan_index: int | None = None):
    array = np.full((frames, 54, 3), value, dtype=float)
    if nan_index is not None:
        array[0, nan_index, 0] = np.nan
    return array


def convert(array, layout=LAYOUT):
    return from_tsl_one_pose_array(
        array,
        sample_id="tsl-one-sample-1",
        signer_id="S01",
        gloss_id="G01",
        layout=layout,
        dataset=DATASET,
        coordinate_space=SPACE,
        timestamps_ms=[0, 33],
    )


def test_layout_is_required() -> None:
    with pytest.raises(UnverifiedLayoutError, match="not published"):
        convert(make_array(), layout=None)


@pytest.mark.parametrize(
    "layout",
    [
        TslOneLayout(left_hand=tuple(range(20)), right_hand=tuple(range(20, 40))),
        TslOneLayout(left_hand=tuple(range(21)), right_hand=tuple(range(20, 41))),
        TslOneLayout(left_hand=tuple(range(21)), right_hand=tuple(range(34, 55))),
    ],
)
def test_invalid_layouts_are_rejected(layout: TslOneLayout) -> None:
    with pytest.raises(SchemaValidationError):
        convert(make_array(), layout=layout)


def test_conversion_preserves_layout_order_and_labels() -> None:
    sample = convert(make_array(frames=2))

    assert len(sample.sequence.frames) == 2
    frame = sample.sequence.frames[0]
    assert [hand.handedness for hand in frame.hands] == ["Left", "Right"]
    assert all(len(hand.landmarks) == 21 for hand in frame.hands)
    assert all(all(hand.valid) for hand in frame.hands)
    assert frame.timestamp_ms == 0
    # Head/neck points are not mapped to pose or face.
    assert frame.pose is None
    assert frame.face is None


def test_invalid_points_are_masked_not_imputed_silently() -> None:
    sample = convert(make_array(nan_index=3))

    left = sample.sequence.frames[0].hands[0]
    assert left.valid[3] is False
    assert left.landmarks[3] == left.landmarks[3]  # placeholder exists but is masked
    assert all(left.valid[index] for index in range(21) if index != 3)


def test_wrong_landmark_count_is_rejected() -> None:
    with pytest.raises(SchemaValidationError, match="54"):
        convert(np.full((1, 40, 3), 0.5))


def test_empty_array_is_rejected() -> None:
    with pytest.raises(SchemaValidationError, match="no frames"):
        convert(np.empty((0, 54, 3)))
