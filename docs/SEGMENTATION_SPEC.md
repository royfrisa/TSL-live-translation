# Sign Segmentation Specification and Annotation Validation

Versioned specification for segmenting Thai Sign Language signing into sign units, annotating boundaries and glosses, and validating annotations before they can support phrase-level production captions.

**Current state:** this document and the schema/validator are implemented. No real segmentation annotation sets, videos, signers, or review results are committed. No segmentation model exists or was trained. All examples and tests use synthetic placeholders.

## 1. Scope and principles

- Segmentation records **sign units** (segments) within a continuously signed sequence and assigns each segment either a registered `gloss_id` or an **explicit unknown** marker.
- Segmentation is a human-linguistic task with uncertainty. Ambiguity must be represented, never auto-resolved or silently dropped.
- Raw video, audio, images, landmarks, face data, and direct signer identifiers are **outside** the annotation schema and outside the gloss registry. Annotation sets reference pseudonymous `sequence_id` and `signer_id` values; the mapping to access-controlled media is stored separately.
- A segment boundary does not imply a sentence, phrase, or translation. Phrase mappings require separate linguistic/translation review and explicit sequence publication approval.

## 2. Segmentation phenomena that must be representable

| Phenomenon | Required treatment |
|---|---|
| **Onset / offset** | Each segment has explicit start and end timestamps (`start_ms`, `end_ms`) and inclusive start/end frame indices (`start_frame`, `end_frame`). Boundaries may be gradual; annotators may mark onset/offset uncertainty. |
| **Transitions** | Movement between signs is not itself a sign segment. Do not force-labelled transitions as unknown signs unless the annotator judges them to be a sign unit; notes may document transitions. |
| **Holds and pauses** | A pause, hold, or lack of movement **must not be assumed to mark a sign boundary**. Boundaries require linguistic/movement/context evidence. Pauses can occur inside a sign or between signs; annotate only where the sign unit actually starts/ends. |
| **Repeats** | Repeated productions of a sign are separate segments with distinct `segment_id` values. Never deduplicate or collapse repeated segments; order and duplicates are preserved. |
| **Overlap / simultaneity** | Two-handed signs, simultaneous events, or overlapping non-manual/body actions may overlap in time/frames. Mark intentional overlap by assigning sharing `overlap_group` to all involved segments. Unmarked overlaps are validation errors; marked overlaps are recorded and never fused/merged automatically. |
| **Co-articulation** | Adjacent signs can blend; boundary placement may be ambiguous. Use `boundary_uncertainty` (`start`/`end` flags plus note) rather than inventing a hard boundary. |
| **Non-manual signals** | Facial expression, mouthing, head/torso movement, and other non-manual markers may co-occur with signs and inform boundaries or meaning. They are not stored as raw face data here; annotators may note them in segment/set notes. Automatic interpretation is out of scope. |
| **Uncertain boundaries** | Represent uncertainty explicitly with `boundary_uncertainty`. Keep unresolved disagreements visible through multi-annotator review; never auto-snap to a frame/timestamp. |
| **Continuous signing without pauses** | Back-to-back signs may have no gap, pause, or hold. Annotations must support adjacent/touching segments; pauses or motion stops are not boundary signals. |
| **Unknown or unassignable gloss** | If a segment is a sign but no approved gloss ID applies, use `gloss_id: null` with `unknown_gloss: true`. Do not invent a gloss or borrow a dataset label without permission. |

## 3. Versioned annotation schema (v1.0)

Documentation schema: [`vocabulary/segmentation_schema.json`](../vocabulary/segmentation_schema.json)
Runtime Pydantic schema: `backend/app/schemas/segmentation.py`
Semantic validator: `backend/app/services/segmentation_validation.py`

### Annotation set fields

| Field | Type | Required | Meaning |
|---|---|---|---|
| `schema_version` | string | yes | Exactly `"1.0"`; mismatches rejected |
| `annotation_set_id` | string (1–64) | yes | Unique identifier for this annotator's set (referenced by phrase `segmentation_evidence`) |
| `sequence_id` | string (1–64) | yes | Pseudonymous sequence identifier |
| `signer_id` | string (1–64) | yes | Pseudonymous signer identifier; no direct identifiers |
| `annotator_id` | string (1–64) | yes | Pseudonymous annotator identifier |
| `annotator_role` | enum | yes | `annotator` or `tsl_reviewer` |
| `created_at` | string (1–32) | yes | Creation date/timestamp (ISO-style or project-defined format) |
| `sequence_start_ms` / `sequence_end_ms` | int ≥ 0 \| null | paired | Optional declared sequence time bounds; must be set together and `end > start` |
| `sequence_start_frame` / `sequence_end_frame` | int ≥ 0 \| null | paired | Optional declared sequence frame bounds; must be set together and `end > start` |
| `review_status` | enum | yes | `unreviewed`, `in_review`, `approved`, `rejected`, `needs_revision` |
| `reviewer_id` / `reviewer_role` / `reviewed_at` | strings/enum | conditionally | All three together; required for `approved`, `rejected`, `needs_revision`; `reviewer_role` is `tsl_reviewer` or `approver` |
| `review_notes` | string \| null | no | Review explanation (max 2000) |
| `segments` | array (1–1000) | yes | Ordered annotation segments |

### Segment fields

| Field | Type | Required | Meaning |
|---|---|---|---|
| `segment_id` | string (1–64) | yes | Unique within the annotation set; duplicates rejected by semantic validation |
| `gloss_id` | string \| null | conditionally | Registered gloss reference; required unless `unknown_gloss: true` |
| `unknown_gloss` | boolean | yes | `true` explicitly marks an unknown/unassignable gloss with `gloss_id: null` |
| `start_ms` / `end_ms` | int ≥ 0 | yes | Segment timestamp bounds; `end_ms > start_ms` |
| `start_frame` / `end_frame` | int ≥ 0 | yes | Inclusive frame range; `end_frame >= start_frame` |
| `confidence` | float ∈ [0,1] \| null | no | Annotator confidence; never invented if unreported |
| `boundary_uncertainty` | object | no (defaults) | `{start: bool, end: bool, note?: string}`; explicit boundary ambiguity |
| `overlap_group` | string \| null | no | Shared group ID for intentional simultaneity/overlap |
| `note` | string \| null | no | Context, co-articulation or non-manual observations (no raw face data) |

The schema rejects unknown fields, raw media fields (`video_path`, `frames`, `face_landmarks`, etc.), and direct media payloads. Identifiers must be non-empty without control characters or surrounding whitespace.

## 4. Validation stages and separation of concerns

These are distinct and must not be conflated:

| Stage | What it establishes | What it does **not** establish |
|---|---|---|
| **1. Schema validation** (`SegmentationAnnotationSet` / `SegmentationValidator.validate_raw`) | Version, required fields, identifier format, numeric ranges, explicit known/unknown gloss, review-record completeness, no unknown/raw-media fields | Linguistic correctness, annotation consistency, or reviewer approval |
| **2. Annotation consistency validation** (`SegmentationValidator.validate`) | Duplicate segment IDs, order, time/frame consistency, sequence bounds, unmarked overlaps, gloss references when registry supplied, review approval when required; reports unknown segments/uncertain boundaries/overlaps without resolving them | That boundaries or glosses are linguistically right, or that reviewers approved the interpretation |
| **3. Human linguistic validation** (review process) | Independent annotators, disagreement review by qualified TSL reviewers, agreed annotation set with recorded approval | Model accuracy or segmentation quality metrics |
| **4. Model segmentation evaluation** (future, blocked) | Comparing a segmentation model's output against a human-approved reference under a pre-declared protocol | Human validation itself; this stage has not started and no model/results exist |

Ambiguities are represented, not auto-resolved: the validator reports `unknown_segment_ids`, `uncertain_boundary_segment_ids`, `overlap_segment_ids`, and warnings alongside errors; it never rewrites boundaries, merges overlaps, or assigns glosses.

## 5. Semantic validation rules

`SegmentationValidator.validate(annotation_set, registry=... , require_review_approved=...)` returns a `SegmentationValidationReport` with `valid`, `errors`, `warnings`, `review_approved`, and the ambiguity lists:

- **Version:** unsupported schema version rejected by Pydantic literal; semantic check also guards.
- **Timestamps / frame ranges:** per-segment `end_ms > start_ms` and `end_frame >= start_frame` (Pydantic); declared sequence bounds must be paired and valid; every segment must lie within declared bounds (`segment_outside_sequence_time_bounds`, `segment_outside_sequence_frame_bounds`).
- **Duplicate IDs:** duplicate `segment_id` values produce `duplicate_segment_id:<id>`.
- **Ordering and boundary consistency:** segments must be non-decreasing by start timestamp (`segments_out_of_order:<prev>:<curr>`); start timestamp and frame ordering must agree (`inconsistent_frame_time_order:<a>:<b>`).
- **Overlap:** pairwise time/frame overlap must agree (`inconsistent_overlap_time_frame:<a>:<b>`). Overlapping segments without a shared `overlap_group` produce `unmarked_overlap:<a>:<b>`; shared groups are allowed and recorded in `overlap_segment_ids`.
- **Gloss references:** when a registry is supplied, every non-unknown `gloss_id` must exist (`unknown_gloss_reference:<segment>:<gloss>`). Explicit unknown segments are valid and listed in `unknown_segment_ids`.
- **Unknown segments:** `unknown_gloss: true` with `gloss_id: null`; schema rejects other combinations. Unknown segments are reported (`explicit_unknown_gloss:<segment>`) and not auto-resolved.
- **Uncertain boundaries:** any uncertain start/end is reported (`uncertain_boundary:<segment>`) and preserved.
- **Review approval:** `review_status: "approved"` requires reviewer identity/role/date; `require_review_approved=True` adds `annotation_set_review_not_approved:<status>` if not approved. Phrase publication must validate referenced sets with `require_review_approved=True`.

## 6. Human validation process

Before a segmentation annotation set can support a phrase mapping:

1. **Independent multi-annotator labelling.** Multiple annotators independently segment and gloss the same pseudonymous sequence without seeing each other's labels. Each annotator's set is stored separately with its own `annotation_set_id` and annotator ID.
2. **Disagreement review.** Qualified TSL reviewers compare all sets, examine boundary disagreements, overlapping/simultaneous regions, co-articulation, repeats, non-manual observations, and unknown glosses, and document resolutions or residual disagreements. Disagreements are not resolved by an algorithm or by validator defaults.
3. **Agreement metrics and boundary tolerance.** The review team defines and documents the agreement metrics and boundary tolerance to use **before** computing/reporting them. No threshold, tolerance value, or agreement result is hard-coded or invented in this repository; any future numeric tolerance must be justified by the linguistic review protocol and recorded with the evaluation. Results must distinguish exact-boundary agreement from within-tolerance agreement and report unresolved disagreement.
4. **Approval record.** An annotation set becomes `review_status: "approved"` only with recorded `reviewer_id`, `reviewer_role`, `reviewed_at`, and optional review notes. Approved sets are referenced by phrase mapping `segmentation_evidence.annotation_set_id`; maintainers validate them with `SegmentationValidator(..., require_review_approved=True)` before publishing the phrase mapping.

Because no real annotation data or reviewers exist, the repository currently contains no agreement metrics, tolerances, thresholds, or conclusions.

## 7. Model segmentation evaluation boundaries (future)

Model segmentation evaluation is separate from annotation validation and human validation:

- A future segmentation model must be evaluated against human-approved reference sets using signer-independent splits (no signer leakage) and a pre-registered protocol.
- Report boundary-detection metrics separately from gloss-recognition metrics and downstream caption outputs; choose boundary tolerance in the protocol, not silently in code.
- Include per-signer/regional variation analysis where data permits; do not claim generalization from synthetic fixtures.
- No segmentation model is trained or simulated now, and no model output may be described as validated segmentation.

## 8. Relation to vocabulary and production captions

- Phrase mappings require approved segmentation evidence (`docs/VOCABULARY_GOVERNANCE.md`).
- Even with approved evidence and a published phrase mapping, production sequence captions remain disabled by default (`enable_sequence_captions=False`); production wiring does not enable them.
- Single-gloss captions remain independent of segmentation annotations. Raw media never enters the registry.

## 9. Dataset and privacy prerequisites

Before collecting or importing any real annotation data, all prerequisites in `docs/DATASET_AUDIT.md` apply: licensing, informed signer consent, annotation/redistribution rights, provenance, privacy minimization, retention/deletion, reviewer qualification, and regional-variation coverage. Do not download external datasets or collect identifiable signer media without authorization.

## 10. Implementation and tests

- Schema: `backend/app/schemas/segmentation.py`, documentation schema `vocabulary/segmentation_schema.json`
- Validator: `backend/app/services/segmentation_validation.py`
- Tests: `tests/backend/test_segmentation_validation.py` (synthetic only)

Run all checks with `./scripts/test_all.sh`. Synthetic validator tests do not demonstrate real TSL annotation quality or reviewer approval.
