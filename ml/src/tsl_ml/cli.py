"""Command-line entry points for inspection, splitting, and training.

Usage:
    python -m tsl_ml.cli profile [--dataset-jsonl PATH] [--output PATH]
    python -m tsl_ml.cli split   [--dataset-jsonl PATH] [--output PATH]
    python -m tsl_ml.cli train   --dataset PATH [--config ml/configs/training.yaml]
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from tsl_ml.adapters.synthetic import SyntheticConfig, generate_synthetic_samples
from tsl_ml.config import load_dataset_config, load_training_config
from tsl_ml.evaluation.metrics import evaluate_predictions
from tsl_ml.features.temporal import default_feature_spec, feature_matrix
from tsl_ml.models.artifact import ModelArtifactMetadata, save_artifact
from tsl_ml.models.baseline import train_baseline
from tsl_ml.reporting import (
    profile_samples,
    render_profile_markdown,
    render_split_markdown,
)
from tsl_ml.schema import CanonicalSample, read_jsonl
from tsl_ml.splitting.signer_split import describe_split, split_by_signer

SYNTHETIC_NOTICE = (
    "SYNTHETIC DEMO DATA: generated fixtures, not Thai Sign Language recordings. "
    "These numbers demonstrate the pipeline only and are not TSL results."
)


def _load_samples(dataset_jsonl: str | None, *, seed: int = 7) -> list[CanonicalSample]:
    if dataset_jsonl:
        return list(read_jsonl(Path(dataset_jsonl)))
    return generate_synthetic_samples(
        SyntheticConfig(signers=6, glosses=4, samples_per_signer=3, seed=seed)
    )


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"wrote {path}")


def _command_profile(args: argparse.Namespace) -> int:
    samples = _load_samples(args.dataset_jsonl)
    profile = profile_samples(samples)
    notice = None if args.dataset_jsonl else SYNTHETIC_NOTICE
    markdown = render_profile_markdown(
        profile,
        title="Dataset profile" if args.dataset_jsonl else "Dataset profile (synthetic demo)",
        notice=notice,
    )
    _write(Path(args.output), markdown)
    return 0


def _command_split(args: argparse.Namespace) -> int:
    samples = _load_samples(args.dataset_jsonl, seed=args.seed)
    split = split_by_signer(samples, seed=args.seed)
    description = describe_split(split)
    notice = None if args.dataset_jsonl else SYNTHETIC_NOTICE
    markdown = render_split_markdown(
        description,
        title="Signer-independent split" if args.dataset_jsonl else "Signer-independent split (synthetic demo)",
        notice=notice,
    )
    _write(Path(args.output), markdown)
    return 0


def _command_train(args: argparse.Namespace) -> int:
    samples = list(read_jsonl(Path(args.dataset)))
    dataset_config = load_dataset_config(Path(args.dataset_config))
    training_config = load_training_config(Path(args.config))

    if len({sample.signer_id for sample in samples}) < 3:
        raise SystemExit("training requires at least 3 signers for a signer-independent split")
    if all(sample.dataset.name == "synthetic" for sample in samples) and not args.allow_synthetic:
        raise SystemExit(
            "refusing to train a baseline on synthetic data without --allow-synthetic "
            "(results would not be TSL recognition)"
        )

    split = split_by_signer(
        samples,
        ratios=dataset_config.split.ratios,
        seed=dataset_config.split.seed,
    )
    spec = default_feature_spec()
    X_train, y_train = feature_matrix(split.train)
    X_test, y_test = feature_matrix(split.test)
    if not X_test:
        raise SystemExit("the test split is empty; cannot evaluate")

    trained = train_baseline(
        X_train,
        y_train,
        config=training_config.baseline,
        feature_spec=spec,
    )
    predictions = [trained.predict(row) for row in X_test]
    evaluation = evaluate_predictions(
        y_test, predictions, labels=list(trained.labels), reference_labels=y_train
    )

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    metrics_path = output_dir / "metrics.json"
    metrics_path.write_text(json.dumps(evaluation.summary(), indent=2), encoding="utf-8")
    print(f"wrote {metrics_path}")
    print(
        f"top1={evaluation.top1_accuracy:.3f} macro_f1={evaluation.macro_f1:.3f} "
        f"(isolated signs only; synthetic={all(s.dataset.name == 'synthetic' for s in samples)})"
    )

    first = samples[0]
    metadata = ModelArtifactMetadata(
        model_id="tsl-baseline",
        model_version=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        dataset_source=first.dataset.name,
        dataset_version=first.dataset.version,
        preprocessing_version=split.train[0].sequence.preprocessing_version,
        feature_schema_version=spec.version,
        gloss_vocabulary_version=training_config.gloss_vocabulary_version,
        training_config=training_config.baseline.to_dict(),
        evaluation_metrics=evaluation.summary(),
        input_dimension=spec.dimension,
        required_features=spec.names,
        missing_feature_handling="zero fill with presence indicator features",
        artifact_checksum="0" * 64,  # replaced by save_artifact
        license=dataset_config.license,
        usage_restrictions="local development only until dataset licensing is resolved",
        created_at=datetime.now(timezone.utc).isoformat(),
        notes={"split_seed": split.seed, "signer_ids": split.signer_ids},
    )
    saved = save_artifact(trained.estimator, metadata, output_dir)
    print(f"saved artifact with checksum {saved.artifact_checksum}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tsl_ml.cli", description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    profile = subparsers.add_parser("profile", help="Profile a canonical dataset")
    profile.add_argument("--dataset-jsonl", default=None)
    profile.add_argument("--output", default="ml/reports/dataset_profile.md")
    profile.set_defaults(handler=_command_profile)

    split = subparsers.add_parser("split", help="Create a signer-independent split")
    split.add_argument("--dataset-jsonl", default=None)
    split.add_argument("--seed", type=int, default=42)
    split.add_argument("--output", default="ml/reports/split_report.md")
    split.set_defaults(handler=_command_split)

    train = subparsers.add_parser("train", help="Train and evaluate the baseline")
    train.add_argument("--dataset", required=True)
    train.add_argument("--config", default="ml/configs/training.yaml")
    train.add_argument("--dataset-config", default="ml/configs/dataset.yaml")
    train.add_argument("--output-dir", default="ml/artifacts/run")
    train.add_argument("--allow-synthetic", action="store_true")
    train.set_defaults(handler=_command_train)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":
    raise SystemExit(main())
