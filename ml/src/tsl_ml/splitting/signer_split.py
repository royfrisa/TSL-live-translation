"""Signer-independent dataset splitting.

A signer may never appear in more than one split: signer identity leaks
appearance, style, and camera conditions, which inflates evaluation scores.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterable

from tsl_ml.schema import CanonicalSample

SPLIT_NAMES = ("train", "validation", "test")
MIN_SIGNERS = len(SPLIT_NAMES)


class SignerLeakageError(ValueError):
    """Raised when a signer appears in multiple splits."""


class InsufficientSignersError(ValueError):
    """Raised when there are too few signers for three disjoint splits."""


@dataclass(frozen=True)
class SplitRatios:
    train: float = 0.7
    validation: float = 0.15
    test: float = 0.15

    def validate(self) -> None:
        values = (self.train, self.validation, self.test)
        if any(value <= 0 for value in values):
            raise ValueError("every split ratio must be > 0")
        if abs(sum(values) - 1.0) > 1e-6:
            raise ValueError("split ratios must sum to 1.0")

    def to_dict(self) -> dict[str, float]:
        return {"train": self.train, "validation": self.validation, "test": self.test}


@dataclass(frozen=True)
class DatasetSplit:
    train: tuple[CanonicalSample, ...]
    validation: tuple[CanonicalSample, ...]
    test: tuple[CanonicalSample, ...]
    signer_ids: dict[str, tuple[str, ...]]
    ratios: SplitRatios
    seed: int

    def as_dict(self) -> dict[str, tuple[CanonicalSample, ...]]:
        return {"train": self.train, "validation": self.validation, "test": self.test}


def assign_signer_splits(
    signer_ids: Iterable[str],
    *,
    ratios: SplitRatios = SplitRatios(),
    seed: int = 42,
) -> dict[str, str]:
    """Deterministically assign each signer to exactly one split.

    Returns a mapping signer_id -> split name. Requires at least 3 signers.
    """

    ratios.validate()
    unique = sorted(set(signer_ids))
    if len(unique) < MIN_SIGNERS:
        raise InsufficientSignersError(
            f"signer-independent splitting needs at least {MIN_SIGNERS} signers, got {len(unique)}"
        )

    shuffled = list(unique)
    random.Random(seed).shuffle(shuffled)
    total = len(shuffled)

    n_train = max(1, round(total * ratios.train))
    n_validation = max(1, round(total * ratios.validation))
    if n_train + n_validation >= total:
        n_train = total - 2
        n_validation = 1
    n_test = total - n_train - n_validation

    assignment: dict[str, str] = {}
    for signer in shuffled[:n_train]:
        assignment[signer] = "train"
    for signer in shuffled[n_train : n_train + n_validation]:
        assignment[signer] = "validation"
    for signer in shuffled[n_train + n_validation : n_train + n_validation + n_test]:
        assignment[signer] = "test"
    return assignment


def split_by_signer(
    samples: Iterable[CanonicalSample],
    *,
    ratios: SplitRatios = SplitRatios(),
    seed: int = 42,
) -> DatasetSplit:
    """Split samples by signer, then verify there is no leakage."""

    materialized = list(samples)
    if not materialized:
        raise ValueError("cannot split an empty dataset")

    assignment = assign_signer_splits(
        (sample.signer_id for sample in materialized), ratios=ratios, seed=seed
    )

    grouped: dict[str, list[CanonicalSample]] = {name: [] for name in SPLIT_NAMES}
    for sample in materialized:
        grouped[assignment[sample.signer_id]].append(sample)

    signer_ids = {
        name: tuple(sorted(signer for signer, split in assignment.items() if split == name))
        for name in SPLIT_NAMES
    }
    split = DatasetSplit(
        train=tuple(grouped["train"]),
        validation=tuple(grouped["validation"]),
        test=tuple(grouped["test"]),
        signer_ids=signer_ids,
        ratios=ratios,
        seed=seed,
    )
    assert_signer_independent(split)
    return split


def assert_signer_independent(split: DatasetSplit) -> None:
    """Raise if any signer (or sample id) appears in more than one split."""

    seen: dict[str, str] = {}
    sample_ids: dict[str, str] = {}
    for name, samples in split.as_dict().items():
        for sample in samples:
            previous = seen.get(sample.signer_id)
            if previous is not None and previous != name:
                raise SignerLeakageError(
                    f"signer {sample.signer_id} appears in both {previous} and {name}"
                )
            seen[sample.signer_id] = name
            if sample.sample_id in sample_ids:
                raise SignerLeakageError(f"sample {sample.sample_id} appears in multiple splits")
            sample_ids[sample.sample_id] = name


def gloss_coverage(split: DatasetSplit) -> dict[str, dict[str, list[str]]]:
    """Report which glosses are missing from each split (never auto-rebalanced)."""

    per_split = {
        name: {sample.gloss_id for sample in samples}
        for name, samples in split.as_dict().items()
    }
    all_glosses = sorted(set().union(*per_split.values()))
    return {
        name: {
            "present": sorted(glosses),
            "missing": sorted(set(all_glosses) - glosses),
        }
        for name, glosses in per_split.items()
    }


def describe_split(split: DatasetSplit) -> dict[str, object]:
    """Structured summary used by the split report."""

    description: dict[str, object] = {
        "seed": split.seed,
        "ratios": split.ratios.to_dict(),
        "signer_ids": {name: list(ids) for name, ids in split.signer_ids.items()},
        "coverage": gloss_coverage(split),
    }
    for name, samples in split.as_dict().items():
        gloss_counts = Counter(sample.gloss_id for sample in samples)
        signer_counts = Counter(sample.signer_id for sample in samples)
        description[name] = {
            "samples": len(samples),
            "signers": dict(sorted(signer_counts.items())),
            "glosses": dict(sorted(gloss_counts.items())),
            "gloss_count": len(gloss_counts),
            "frame_count": sum(len(sample.sequence.frames) for sample in samples),
        }
    return description


def summarize_session_duplicates(samples: Iterable[CanonicalSample]) -> dict[str, int]:
    """Count (signer, session) groups with multiple samples for duplicate review."""

    sessions: dict[tuple[str, str], int] = defaultdict(int)
    for sample in samples:
        sessions[(sample.signer_id, sample.session_id or "unknown")] += 1
    return {
        f"{signer}:{session}": count
        for (signer, session), count in sorted(sessions.items())
        if count > 1
    }
