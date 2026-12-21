"""Signer-independent splitting."""

from .signer_split import (
    DatasetSplit,
    InsufficientSignersError,
    SignerLeakageError,
    SplitRatios,
    assert_signer_independent,
    assign_signer_splits,
    describe_split,
    gloss_coverage,
    split_by_signer,
    summarize_session_duplicates,
)

__all__ = [
    "DatasetSplit",
    "InsufficientSignersError",
    "SignerLeakageError",
    "SplitRatios",
    "assert_signer_independent",
    "assign_signer_splits",
    "describe_split",
    "gloss_coverage",
    "split_by_signer",
    "summarize_session_duplicates",
]
