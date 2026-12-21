"""Signer-independent splitting tests."""

from __future__ import annotations

from dataclasses import replace

import pytest

from tsl_ml.adapters.synthetic import SyntheticConfig, generate_synthetic_samples
from tsl_ml.splitting.signer_split import (
    DatasetSplit,
    InsufficientSignersError,
    SignerLeakageError,
    SplitRatios,
    assign_signer_splits,
    assert_signer_independent,
    describe_split,
    gloss_coverage,
    split_by_signer,
)


def samples(signers: int = 10):
    return generate_synthetic_samples(
        SyntheticConfig(signers=signers, glosses=3, samples_per_signer=2, seed=11)
    )


def test_assignment_is_deterministic_and_complete() -> None:
    signer_ids = [f"S{index:02d}" for index in range(1, 21)]

    first = assign_signer_splits(signer_ids, seed=7)
    second = assign_signer_splits(signer_ids, seed=7)

    assert first == second
    assert set(first) == set(signer_ids)
    assert set(first.values()) == {"train", "validation", "test"}


def test_different_seeds_change_assignment() -> None:
    signer_ids = [f"S{index:02d}" for index in range(1, 31)]

    assert assign_signer_splits(signer_ids, seed=1) != assign_signer_splits(signer_ids, seed=2)


def test_too_few_signers_are_rejected() -> None:
    with pytest.raises(InsufficientSignersError, match="at least 3"):
        assign_signer_splits(["S01", "S02"])


@pytest.mark.parametrize(
    "ratios",
    [SplitRatios(train=0.8, validation=0.2, test=0.2), SplitRatios(train=0.0, validation=0.5, test=0.5)],
)
def test_invalid_ratios_are_rejected(ratios: SplitRatios) -> None:
    with pytest.raises(ValueError):
        ratios.validate()


def test_split_has_no_signer_leakage() -> None:
    split = split_by_signer(samples(12), seed=3)

    assert_signer_independent(split)
    train_signers = {s.signer_id for s in split.train}
    validation_signers = {s.signer_id for s in split.validation}
    test_signers = {s.signer_id for s in split.test}
    assert not train_signers & validation_signers
    assert not train_signers & test_signers
    assert not validation_signers & test_signers
    assert len(train_signers) + len(validation_signers) + len(test_signers) == 12


def test_split_preserves_every_sample_exactly_once() -> None:
    dataset = samples(9)

    split = split_by_signer(dataset, seed=5)

    ids = [s.sample_id for s in split.train + split.validation + split.test]
    assert sorted(ids) == sorted(s.sample_id for s in dataset)
    assert len(ids) == len(set(ids))


def test_split_is_repeatable() -> None:
    dataset = samples(9)

    first = split_by_signer(dataset, seed=5)
    second = split_by_signer(dataset, seed=5)

    assert first.signer_ids == second.signer_ids
    assert [s.sample_id for s in first.train] == [s.sample_id for s in second.train]


def test_empty_dataset_is_rejected() -> None:
    with pytest.raises(ValueError, match="empty"):
        split_by_signer([])


def test_leakage_detector_catches_tampered_split() -> None:
    split = split_by_signer(samples(6), seed=1)
    leaked = DatasetSplit(
        train=split.train,
        validation=split.validation + (split.train[0],),
        test=split.test,
        signer_ids=split.signer_ids,
        ratios=split.ratios,
        seed=split.seed,
    )

    with pytest.raises(SignerLeakageError, match="appears in both"):
        assert_signer_independent(leaked)


def test_duplicate_sample_across_splits_is_caught() -> None:
    # Same sample id under a different signer isolates the sample-id check.
    split = split_by_signer(samples(6), seed=1)
    duplicated = DatasetSplit(
        train=split.train,
        validation=split.validation,
        test=split.test + (replace(split.train[0], signer_id="S99"),),
        signer_ids=split.signer_ids,
        ratios=split.ratios,
        seed=split.seed,
    )

    with pytest.raises(SignerLeakageError, match="multiple splits"):
        assert_signer_independent(duplicated)


def test_gloss_coverage_reports_missing_classes() -> None:
    split = split_by_signer(samples(6), seed=1)

    coverage = gloss_coverage(split)

    assert set(coverage) == {"train", "validation", "test"}
    for report in coverage.values():
        assert not set(report["present"]) & set(report["missing"])


def test_description_contains_counts_and_signers() -> None:
    split = split_by_signer(samples(8), seed=2)

    description = describe_split(split)

    assert description["seed"] == 2
    assert sum(description[name]["samples"] for name in ("train", "validation", "test")) == len(samples(8))
    assert set(description["signer_ids"]) == {"train", "validation", "test"}
