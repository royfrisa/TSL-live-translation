# Model Artifact Format

Versioned on-disk format for recognition models (`tsl-model-artifact-1`). Defined by the ML pipeline (`ml/src/tsl_ml/models/artifact.py`) and consumed by the backend (`backend/app/ml/model_loader.py`).

## Layout

```text
<artifact-dir>/
  metadata.json    versioned metadata (below)
  model.joblib     serialized estimator; its SHA-256 is stored in metadata
```

No model weights are committed to this repository. Artifact directories are git-ignored (`ml/artifacts/**`) and must remain local until licensing permits distribution.

## metadata.json

| Field | Type | Meaning |
|---|---|---|
| `format_version` | string | Must be `tsl-model-artifact-1` |
| `model_id` | string | Stable model family id |
| `model_version` | string | Version of this trained model |
| `dataset_source` | string | Dataset name |
| `dataset_version` | string \| null | Dataset version |
| `preprocessing_version` | string | e.g. `tsl-preprocess-1` |
| `feature_schema_version` | string | e.g. `tsl-features-1`; must have a registered extractor |
| `gloss_vocabulary_version` | string | Vocabulary version used for labels |
| `training_config` | object | Hyperparameters and (optionally) `confidence_threshold` |
| `evaluation_metrics` | object | Held-out metrics recorded at training time |
| `input_dimension` | int > 0 | Must equal the feature extractor dimension |
| `required_features` | string[] | Must equal the extractor feature names, order included |
| `missing_feature_handling` | string | Documented imputation policy |
| `artifact_checksum` | string | SHA-256 (hex) of `model.joblib` |
| `license` | string | Dataset/model license as recorded |
| `usage_restrictions` | string | Redistribution/usage limits |
| `created_at` | string | ISO timestamp |
| `notes` | object | Optional extra context |

Example (structure only; values are illustrative):

```json
{
  "format_version": "tsl-model-artifact-1",
  "model_id": "tsl-baseline",
  "model_version": "20260101T000000Z",
  "dataset_source": "tsl-one",
  "dataset_version": null,
  "preprocessing_version": "tsl-preprocess-1",
  "feature_schema_version": "tsl-features-1",
  "gloss_vocabulary_version": "v1",
  "input_dimension": 57,
  "required_features": ["left_hand_present_mean", "..."],
  "missing_feature_handling": "zero fill with presence indicator features",
  "artifact_checksum": "<64 hex characters>",
  "license": "UNRESOLVED",
  "usage_restrictions": "local development only",
  "created_at": "2026-01-01T00:00:00+00:00",
  "training_config": { "model": "svc", "confidence_threshold": null },
  "evaluation_metrics": {}
}
```

## Load sequence (backend)

1. Directory and both files exist.
2. `metadata.json` parses as JSON.
3. Required fields present; format version supported; checksum is a 64-char digest; input dimension positive; required features are strings.
4. SHA-256 of `model.joblib` equals `artifact_checksum`.
5. Optional expected feature-schema and model-version pins match.
6. Estimator is deserialized (lazy `joblib` import; requires ML dependencies).
7. Registry checks feature-schema registration, dimension, and feature-name equality.

Any failure yields `ModelStatusResponse(status="error")`; the API keeps running and frame acknowledgements are unaffected.

## Security and permissions

- **Only load artifacts from trusted paths.** `joblib`/pickle deserialization can execute arbitrary code; the checksum proves integrity, not safety.
- Do not distribute weights unless the dataset license and signer consent allow it (see `docs/DATASET_AUDIT.md`).
- The backend never imports training modules; it only reads this documented format.
