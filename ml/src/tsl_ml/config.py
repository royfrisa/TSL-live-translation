"""Typed configuration loaded from the YAML files in ml/configs/."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tsl_ml.models.baseline import BaselineConfig
from tsl_ml.splitting.signer_split import SplitRatios


@dataclass(frozen=True)
class SplitConfig:
    ratios: SplitRatios = field(default_factory=SplitRatios)
    seed: int = 42


@dataclass(frozen=True)
class DatasetConfig:
    name: str = "tsl-one"
    adapter: str = "tsl_one"
    source_url: str | None = "https://tsl-one.github.io/"
    license: str = "UNRESOLVED - see docs/DATASET_AUDIT.md"
    max_sequence_length: int = 64
    normalization: str = "shoulder_center"
    split: SplitConfig = field(default_factory=SplitConfig)


@dataclass(frozen=True)
class TrainingConfig:
    baseline: BaselineConfig = field(default_factory=BaselineConfig)
    gloss_vocabulary_version: str = "unversioned"
    artifact_dir: str = "ml/artifacts"
    max_sequence_length: int = 64


def load_yaml(path: Path) -> dict[str, Any]:
    """Read YAML (PyYAML is an optional ML dependency)."""

    import yaml  # lazy: only needed when configs are used

    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a mapping")
    return data


def _require_mapping(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key, {})
    if not isinstance(value, dict):
        raise ValueError(f"{key} must be a mapping")
    return value


def load_dataset_config(path: Path) -> DatasetConfig:
    data = load_yaml(path)
    dataset = _require_mapping(data, "dataset")
    split = _require_mapping(data, "split")
    ratios = _require_mapping(split, "ratios")
    preprocessing = _require_mapping(data, "preprocessing")

    config = DatasetConfig(
        name=str(dataset.get("name", "tsl-one")),
        adapter=str(dataset.get("adapter", "tsl_one")),
        source_url=dataset.get("source_url"),
        license=str(dataset.get("license", "UNRESOLVED")),
        max_sequence_length=int(preprocessing.get("max_sequence_length", 64)),
        normalization=str(preprocessing.get("normalization", "shoulder_center")),
        split=SplitConfig(
            ratios=SplitRatios(
                train=float(ratios.get("train", 0.7)),
                validation=float(ratios.get("validation", 0.15)),
                test=float(ratios.get("test", 0.15)),
            ),
            seed=int(split.get("seed", 42)),
        ),
    )
    config.split.ratios.validate()
    if config.max_sequence_length < 1:
        raise ValueError("max_sequence_length must be >= 1")
    return config


def load_training_config(path: Path) -> TrainingConfig:
    data = load_yaml(path)
    model = _require_mapping(data, "model")
    baseline = BaselineConfig(
        model=str(model.get("type", "svc")),
        C=float(model.get("C", 1.0)),
        gamma=str(model.get("gamma", "scale")),
        n_estimators=int(model.get("n_estimators", 200)),
        max_depth=model.get("max_depth"),
        random_state=int(data.get("seed", 42)),
        confidence_threshold=model.get("confidence_threshold"),
    )
    baseline.validate()
    return TrainingConfig(
        baseline=baseline,
        gloss_vocabulary_version=str(data.get("gloss_vocabulary_version", "unversioned")),
        artifact_dir=str(data.get("artifact_dir", "ml/artifacts")),
        max_sequence_length=int(data.get("max_sequence_length", 64)),
    )
