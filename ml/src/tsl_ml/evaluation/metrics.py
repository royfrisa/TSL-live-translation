"""Evaluation metrics for isolated-sign recognition.

Reports accuracy alongside class-balanced measures because gloss classes and
signers are unevenly distributed. Metrics are only meaningful on the isolated
signer-independent test split.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Sequence


@dataclass(frozen=True)
class EvaluationResult:
    labels: tuple[str, ...]
    top1_accuracy: float
    balanced_accuracy: float
    macro_precision: float
    macro_recall: float
    macro_f1: float
    per_class_f1: dict[str, float]
    per_class_support: dict[str, int]
    confusion_matrix: tuple[tuple[int, ...], ...]
    majority_class: str | None
    majority_class_accuracy: float | None

    def summary(self) -> dict[str, Any]:
        return {
            "labels": list(self.labels),
            "top1_accuracy": self.top1_accuracy,
            "balanced_accuracy": self.balanced_accuracy,
            "macro_precision": self.macro_precision,
            "macro_recall": self.macro_recall,
            "macro_f1": self.macro_f1,
            "per_class_f1": self.per_class_f1,
            "per_class_support": self.per_class_support,
            "confusion_matrix": [list(row) for row in self.confusion_matrix],
            "majority_class": self.majority_class,
            "majority_class_accuracy": self.majority_class_accuracy,
        }


def evaluate_predictions(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    *,
    labels: Sequence[str] | None = None,
    reference_labels: Sequence[str] | None = None,
) -> EvaluationResult:
    """Compute held-out metrics.

    ``reference_labels`` (e.g. training labels) supplies the majority-class
    reference without peeking at the test labels' distribution.
    """

    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have the same length")
    if not y_true:
        raise ValueError("cannot evaluate an empty prediction set")

    from sklearn.metrics import (  # imported lazily: optional ML dependency
        accuracy_score,
        balanced_accuracy_score,
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
    )

    resolved_labels = tuple(sorted(labels if labels is not None else set(y_true) | set(y_pred)))
    unknown = set(y_true) - set(resolved_labels)
    if unknown:
        raise ValueError(f"labels do not cover the true classes: {sorted(unknown)}")

    per_class_f1 = f1_score(
        y_true, y_pred, labels=list(resolved_labels), average=None, zero_division=0
    )
    supports = Counter(y_true)
    matrix = confusion_matrix(y_true, y_pred, labels=list(resolved_labels))

    majority_class = None
    majority_accuracy = None
    if reference_labels:
        majority_class = Counter(reference_labels).most_common(1)[0][0]
        majority_accuracy = sum(1 for value in y_true if value == majority_class) / len(y_true)

    return EvaluationResult(
        labels=resolved_labels,
        top1_accuracy=float(accuracy_score(y_true, y_pred)),
        balanced_accuracy=float(balanced_accuracy_score(y_true, y_pred)),
        macro_precision=float(
            precision_score(y_true, y_pred, labels=list(resolved_labels), average="macro", zero_division=0)
        ),
        macro_recall=float(
            recall_score(y_true, y_pred, labels=list(resolved_labels), average="macro", zero_division=0)
        ),
        macro_f1=float(
            f1_score(y_true, y_pred, labels=list(resolved_labels), average="macro", zero_division=0)
        ),
        per_class_f1={label: float(score) for label, score in zip(resolved_labels, per_class_f1)},
        per_class_support={label: supports.get(label, 0) for label in resolved_labels},
        confusion_matrix=tuple(tuple(int(value) for value in row) for row in matrix),
        majority_class=majority_class,
        majority_class_accuracy=majority_accuracy,
    )


def per_signer_accuracy(
    signer_ids: Sequence[str], y_true: Sequence[str], y_pred: Sequence[str]
) -> dict[str, float]:
    """Accuracy per signer (returns an empty dict if no samples match)."""

    if not (len(signer_ids) == len(y_true) == len(y_pred)):
        raise ValueError("signer_ids, y_true and y_pred must have the same length")

    hits: dict[str, int] = {}
    totals: dict[str, int] = {}
    for signer, truth, prediction in zip(signer_ids, y_true, y_pred):
        totals[signer] = totals.get(signer, 0) + 1
        hits[signer] = hits.get(signer, 0) + (1 if truth == prediction else 0)
    return {signer: hits[signer] / totals[signer] for signer in sorted(totals)}
