# Data Dictionary

Definitions for the canonical ML representation (`tsl-ml-sample-1`), its provenance manifest, features, and artifact metadata.

Implementation: `ml/src/tsl_ml/schema.py` (samples), `manifest.py` (provenance), `features/temporal.py` (features), `models/artifact.py` (artifacts).

## CanonicalSample

One labelled recording (a sign performed by a signer), serialized as a line in JSONL.

| Field | Type | Required | Meaning |
|---|---|---|---|
| `schema_version` | string | yes | `"tsl-ml-sample-1"`; mismatches are rejected |
| `sample_id` | string | yes | Unique across a dataset; duplicates rejected on load |
| `dataset` | `DatasetSource` | yes | Provenance of the source |
| `signer_id` | string | yes | Pseudonymous signer identifier from the source dataset |
| `session_id` | string \| null | no | Recording session identifier when available |
| `gloss_id` | string | yes | Isolated-sign label (a gloss, not a translation) |
| `sequence` | `CanonicalSequence` | yes | Frames, coordinate-space declaration, preprocessing version |

## DatasetSource

| Field | Type | Meaning |
|---|---|---|
| `name` | string | e.g. `tsl-one`, `synthetic` |
| `version` | string \| null | Source version/commit when known |
| `source_url` | string \| null | Where it came from |
| `license` | string \| null | Recorded license text/identifier; `UNRESOLVED` when unknown |

## CanonicalSequence

| Field | Type | Meaning |
|---|---|---|
| `frames` | `Frame[]` | At least one; `frame_index` strictly increasing; timestamps non-decreasing |
| `coordinate_space.normalized` | string | Target space of `landmarks`, e.g. `image-normalized`, or `unknown` |
| `coordinate_space.world` | string \| null | Target space of `world_landmarks` (`metric-model-space`) or null when absent |
| `preprocessing_version` | string | `raw`, `tsl-preprocess-1`, … |

## Frame

| Field | Type | Missing semantics |
|---|---|---|
| `frame_index` | int ≥ 0 | Required |
| `timestamp_ms` | int ≥ 0 \| null | `null` when the source has no timing |
| `hands` | `Hand[]` (≤ 2) | Empty list = no hand detected |
| `pose` | `Pose` \| null | `null` = no pose detected |
| `face` | `Face` \| null | `null` = no face data |

## Hand

| Field | Type | Notes |
|---|---|---|
| `handedness` | `"Left"` \| `"Right"` \| null | Copied from the model; never inferred |
| `handedness_score` | float ∈ [0,1] \| null | null when not reported |
| `landmarks` | `Landmark[21]` | Normalized image coordinates |
| `world_landmarks` | `Landmark[21]` \| null | Metric space, kept separate |
| `valid` | bool[21] | Per-point validity mask |

## Pose

`landmarks`: `Landmark[33]` (normalized), `world_landmarks`: `Landmark[33]` | null, `valid`: bool[33].

## Face

`landmarks`: `Landmark[]` | null (full mesh only when permitted; null otherwise), `blendshapes`: `{category_name: score}`.

## Landmark

| Field | Type | Missing semantics |
|---|---|---|
| `x`, `y`, `z` | finite float | Required; non-finite values are rejected |
| `visibility` | float ∈ [0,1] \| null | `null` when not supplied; never defaulted |
| `presence` | float ∈ [0,1] \| null | Same |

Normalized (`landmarks`) and world (`world_landmarks`) points are stored in separate arrays and never converted into each other.

## Validity masks and imputation

- `valid[i] = false` marks a point the source could not provide. The point's coordinates are placeholders and **must not be treated as observations**.
- No imputation happens in the canonical format. Feature extraction performs the only imputation: absent hand/pose values become `0.0`, always accompanied by `*_present` indicator features.
- Padded frames in sequence batches are `None` and marked in `frame_mask`.

## Provenance manifest (`tsl-ml-manifest-1`)

| Field | Meaning |
|---|---|
| `source_dataset`, `source_version`, `source_url`, `download_date` | Where the data came from |
| `license` | Recorded terms (never assumed) |
| `file_checksums` | SHA-256 per source file name |
| `preprocessing_version` | Version of the pipeline that produced the samples |
| `sample_count`, `gloss_count`, `signer_count` | Summary counts |
| `created_at`, `schema_version` | Timestamps and format version |

## Feature vector (`tsl-features-1`)

Fixed-length vector (`FeatureSpec.dimension`, names in `FeatureSpec.names`):

- Per frame, per hand slot (`left`, `right`): presence, centroid x/y/z, spread, wrist x/y/z.
- Per frame, pose: presence, left/right wrist relative to the shoulder centre, shoulder width, left/right elbow angle.
- Aggregated over frames: mean and standard deviation of every per-frame feature.
- Temporal: duration (ms), frame count, left/right hand path velocity, pose centre velocity.

All values are finite; any non-finite computed value is replaced by `0.0` (and missingness remains visible through presence flags).

## Model artifact metadata (`tsl-model-artifact-1`)

`model_id`, `model_version`, `dataset_source`, `dataset_version`, `preprocessing_version`, `feature_schema_version`, `gloss_vocabulary_version`, `training_config`, `evaluation_metrics`, `input_dimension`, `required_features`, `missing_feature_handling`, `artifact_checksum` (SHA-256 of the model file), `license`, `usage_restrictions`, `created_at`, `format_version`.

## Relationship to the live/wire contract

| Canonical | Wire contract 1.0 (`docs/LANDMARK_DATA_CONTRACT.md`) |
|---|---|
| `CanonicalSample.sequence.frames[]` | One `landmark_frame` message per frame |
| `Hand.landmarks` / `world_landmarks` | `hands[].landmarks` / `world_landmarks` |
| `Pose` | `pose` |
| `Face.blendshapes` (dict) | `face.blendshapes[]` (list of category/score) |
| `valid` masks | Derived by the browser (a dropped entity is absent); not transmitted |

The wire contract is optimized for transport; the canonical format is optimized for training. The live adapter (`adapters/live.py`) performs the conversion without merging coordinate spaces.
