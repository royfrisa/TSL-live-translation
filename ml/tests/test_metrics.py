"""Metric calculation tests with hand-computed expectations."""

from __future__ import annotations

import pytest

from tsl_ml.evaluation.metrics import evaluate_predictions, per_signer_accuracy


def test_perfect_predictions() -> None:
    result = evaluate_predictions(["A", "B", "B"], ["A", "B", "B"])

    assert result.top1_accuracy == 1.0
    assert result.macro_f1 == 1.0
    assert result.per_class_f1 == {"A": 1.0, "B": 1.0}
    assert result.confusion_matrix == ((1, 0), (0, 2))


def test_hand_computed_multiclass_example() -> None:
    # A: tp=1, fn=1 -> precision 1.0, recall 0.5, f1 2/3
    # B: tp=2, fp=1 -> precision 2/3, recall 1.0, f1 0.8
    result = evaluate_predictions(["A", "A", "B", "B"], ["A", "B", "B", "B"])

    assert result.top1_accuracy == pytest.approx(0.75)
    assert result.balanced_accuracy == pytest.approx(0.75)
    assert result.macro_precision == pytest.approx((1.0 + 2 / 3) / 2)
    assert result.macro_recall == pytest.approx((0.5 + 1.0) / 2)
    assert result.macro_f1 == pytest.approx((2 / 3 + 0.8) / 2)
    assert result.per_class_f1["A"] == pytest.approx(2 / 3)
    assert result.per_class_f1["B"] == pytest.approx(0.8)
    assert result.confusion_matrix == ((1, 1), (0, 2))
    assert result.per_class_support == {"A": 2, "B": 2}


def test_majority_reference_uses_provided_training_labels() -> None:
    result = evaluate_predictions(
        ["A", "A", "B", "B"],
        ["A", "B", "B", "B"],
        reference_labels=["A", "A", "A", "B"],
    )

    assert result.majority_class == "A"
    assert result.majority_class_accuracy == pytest.approx(0.5)


def test_explicit_labels_keep_zero_support_classes() -> None:
    with pytest.warns(UserWarning):
        result = evaluate_predictions(["A"], ["A"], labels=["A", "B"])

    assert result.labels == ("A", "B")
    assert result.per_class_support["B"] == 0
    assert result.per_class_f1["B"] == 0.0


def test_prediction_outside_labels_is_still_scored() -> None:
    with pytest.warns(UserWarning):
        result = evaluate_predictions(["A", "A"], ["A", "C"])

    assert result.top1_accuracy == pytest.approx(0.5)
    assert set(result.labels) == {"A", "C"}


def test_length_mismatch_is_rejected() -> None:
    with pytest.raises(ValueError, match="same length"):
        evaluate_predictions(["A"], ["A", "B"])


def test_empty_input_is_rejected() -> None:
    with pytest.raises(ValueError, match="empty"):
        evaluate_predictions([], [])


def test_labels_must_cover_true_classes() -> None:
    with pytest.raises(ValueError, match="cover"):
        evaluate_predictions(["A", "B"], ["A", "B"], labels=["A"])


def test_per_signer_accuracy() -> None:
    result = per_signer_accuracy(
        ["S01", "S01", "S02", "S02"],
        ["A", "B", "A", "B"],
        ["A", "A", "A", "B"],
    )

    assert result == {"S01": 0.5, "S02": 1.0}


def test_per_signer_length_mismatch() -> None:
    with pytest.raises(ValueError, match="same length"):
        per_signer_accuracy(["S01"], ["A", "B"], ["A", "B"])
