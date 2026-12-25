# Bilingual Gloss & Caption Engine

Deterministic gloss-to-caption layer: validates a prediction's gloss content, resolves reviewed Thai and English mappings from a versioned, human-governed registry, and emits a standardized `caption_update`.

**This is not sentence-level Thai Sign Language translation.** A gloss labels a sign or linguistic unit; it is not a word in a sentence. TSL grammar, spatial structure, non-manual markers, and context are not modelled here. No LLM, grammar rules, or word-for-word sentence generation are used. Only explicitly reviewed gloss or phrase mappings stored in the registry can produce text.

## Status

| Item | State |
|---|---|
| Pipeline (`GlossProcessor → TranslationResolver → CaptionFormatter`) | Implemented |
| Registry schema, versioning, phrase-mapping extension point | Implemented |
| Vocabulary governance lifecycle and approval schema (Step 10) | Implemented |
| Segmentation specification, annotation schema, and validator (Step 10) | Implemented |
| Backend service, WebSocket event, duplicate suppression | Implemented |
| Frontend validation, bounded history, caption display | Implemented |
| Verified TSL vocabulary and phrase mappings | **None available** — production registry is empty |
| Verified segmentation annotations / human review results | **None available** |
| Production sequence-level captions | **Disabled by default** — blocked on real reviewers, annotations, and explicit approval |
| Real caption validation with TSL reviewers | **Blocked** |

No real gloss meanings or translations were invented. Automated tests use `tests/fixtures/gloss_registry_test.json`, which is explicitly marked synthetic; its Thai/English strings, reviewers, and annotation evidence are placeholders only.

## Pipeline architecture

```text
SignPrediction
  │  validated schema (prediction.py)
  ▼
GlossProcessor       (app/services/gloss_processor.py)
  │  immutable GlossSequence: order preserved, metadata copied,
  │  empty/malformed/duplicate diagnostics, input never mutated
  ▼
TranslationResolver  (app/services/translation_resolver.py)
  │  single published gloss, or exact published phrase mapping with
  │  approved segmentation evidence and explicit default-off sequence policy
  │  explicit complete / unavailable / review_required / unknown statuses
  │  never concatenates per-gloss captions
  ▼
CaptionFormatter     (app/services/caption_formatter.py)
  │  standardized CaptionUpdate, prediction traceability copied
  ▼
CaptionUpdate        (app/schemas/caption.py)
```

`CaptionService` (`app/services/caption_service.py`) is the facade used by the WebSocket endpoint. It is independent of the recognition model and receives only validated prediction events. `caption_for_sequence` is the future sequence-aware entry point; the current prediction contract still provides one `gloss_id` per prediction.

### GlossProcessor

- Accepts one validated prediction gloss or an explicit ordered gloss sequence.
- Preserves ordering, duplicates, timestamps, `stream_id`, `window_id`, `sequence_start`/`sequence_end`, model version, latency, confidence and mock flag.
- Reports empty sequences, malformed entries (non-string, empty, overlong, control characters, surrounding whitespace), duplicate positions, and malformed metadata as explicit issues; no exception escapes into the WebSocket loop.
- Never modifies the original prediction or input list. Non-recognition predictions produce no caption event.
- “Unsupported” glosses (not in the vocabulary) are resolved by `TranslationResolver`, not guessed here.

### TranslationResolver

- Language resources live in `vocabulary/gloss_registry.json`, separate from application logic.
- **Single-gloss sequences** resolve through the fully governed published entry. Only `workflow_status=published` with `mapping_status=approved`, `review_status=approved`, both captions, both approved review records, and approver authorization produces `complete` / `caption_ready`. `approved` but unpublished remains `review_required`. Deprecated/rejected/withdrawn/incomplete produce `unavailable`; missing gloss produces `unknown`.
- **Multi-gloss sequences never concatenate per-gloss captions.** Individual reviewed gloss translations are not an approved phrase and cannot become a sentence.
- Resolves an exact ordered phrase mapping first when registered. An existing but unapproved/draft/pending phrase mapping produces an explicit review/unavailable status and does **not** silently fall back to per-gloss captions.
- A phrase mapping can produce sequence text only when all of these hold:
  1. the mapping is published with recorded linguistic review, translation review, and approver authorization;
  2. `segmentation_evidence` is present with approved review status and schema version `1.0`;
  3. the resolver's explicit `enable_sequence_captions` policy is enabled.
  The policy defaults to `False` and production wiring never enables it.
- Multi-gloss sequences without an exact phrase mapping return `unknown` if any gloss is missing, `unavailable` if any gloss is deprecated/rejected/incomplete, otherwise `review_required`. No caption text is returned.
- Carries the registry `vocabulary_version` for mapping traceability.

### CaptionFormatter

Statuses:

| Resolution | `caption_status` | Caption fields |
|---|---|---|
| Complete published single-gloss mapping | `caption_ready` | Thai + English |
| Complete published phrase mapping with approved segmentation evidence and explicitly enabled sequence policy | `caption_ready` | Thai + English (phrase) |
| Legacy `partial_translation` status | `partial_translation` | Accepted/displayed by the wire contract for backward compatibility; **not emitted by the production resolver or formatter** |
| Gloss not in registry | `unknown_gloss` | none |
| Draft/pending/in-review/approved-not-published mapping, or multi-gloss sequence without an approved phrase/caption policy | `review_required` | none |
| Deprecated/rejected/withdrawn/incomplete mapping | `translation_unavailable` | none |

`partial_translation` is never presented as a complete translation. Other non-ready statuses carry no caption text. The formatter includes a defense-in-depth guard: multi-gloss text is stripped to `review_required` unless the resolution came from a single complete exact phrase mapping.

Traceability fields copied from the source prediction: `stream_id`, `window_id`, `gloss_id` / `gloss_sequence`, `sequence_start`, `sequence_end`, `model_version`, `confidence`, `prediction_timestamp_ms`, `is_mock`, plus registry `vocabulary_version` and reviewer `usage_note`. Confidence remains an **uncalibrated classifier score**, not a probability that the caption is correct.

## Step 9 → Step 10 migration (production caption restrictions)

The Step 9 engine could join per-gloss captions with `" · "` into a sequence `caption_ready`, or emit `partial_translation` with the reviewed subset of a mixed sequence. Step 10 restricts that behavior without changing the `caption_update` wire schema:

| Input | Step 9 behavior | Step 10 behavior |
|---|---|---|
| Single published gloss | `caption_ready` | `caption_ready` (unchanged, compatible) |
| Two individually published glosses, no phrase mapping | `caption_ready` with joined per-gloss text | `review_required`, no text |
| Published gloss + unknown gloss | `partial_translation` with one gloss text | `unknown_gloss`, no text |
| Published gloss + deprecated/incomplete gloss | `partial_translation` with one gloss text | `translation_unavailable`, no text |
| Published phrase mapping, sequence policy not enabled (default) | `caption_ready` phrase text | `review_required`, no text |
| Published phrase mapping with approved evidence and explicit policy enabled | `caption_ready` phrase text | `caption_ready` phrase text (synthetic tests only; production policy remains off) |

- No claim in `CaptionUpdate` replaced an existing field or added a new one; `partial_translation` remains valid in the schema, transport validation, and UI for legacy/received events, but the production resolver and formatter no longer generate it from concatenated glosses or partial subsets.
- No sentence-level or continuous signing captions are enabled. Production wiring does not pass `enable_sequence_captions=True`.

## Registry

Location: [`vocabulary/gloss_registry.json`](../vocabulary/gloss_registry.json) (shared, versioned), with:

- [`vocabulary/schema.json`](../vocabulary/schema.json) — documentation schema (Pydantic validates at runtime; a backend test compares field names).
- [`vocabulary/registry_metadata.json`](../vocabulary/registry_metadata.json) — version, review policy, provenance, entry count and phrase mapping count (validated against the registry).
- [`vocabulary/segmentation_schema.json`](../vocabulary/segmentation_schema.json) — documentation schema for versioned segmentation annotations.

Configuration: `GLOSS_REGISTRY_PATH` (defaults to the repository `vocabulary/gloss_registry.json`).

### Entry fields

| Field | Meaning |
|---|---|
| `gloss_id` | Unique identifier (duplicates rejected) |
| `display_name` | Human-readable name |
| `definition` | Definition/usage explanation (required for production-approved entries) |
| `thai_caption`, `english_caption` | Reviewed equivalents (non-empty required for publication) |
| `usage_note` | Context for reviewers; shown separately, never merged into the caption |
| `mapping_status` | `draft`, `pending_review`, `approved`, `deprecated` |
| `review_status` | `unreviewed`, `in_review`, `approved`, `rejected` |
| `workflow_status` | `proposed`, `linguistic_review`, `translation_review`, `approved`, `published`, `rejected`, `needs_revision`, `deprecated`, `withdrawn` |
| `vocabulary_version` | Must equal the registry version |
| `source_reference` | Required provenance of the mapping (citation/URL/permission reference) |
| `linguistic_review` | Recorded TSL reviewer identity/qualification/role/date/decision |
| `translation_review` | Recorded Thai/English translation reviewer identity/qualification/role/date/decision |
| `approval` | Approver authorization identity/role/date |
| `status_reason` | Required for rejected, needs-revision, deprecated, or withdrawn states |
| `alternatives[]` | Reviewed contextual/regional alternatives with Thai, English, and optional context |
| `reviewer` | Optional legacy descriptive metadata (not sufficient for governance) |

A sign need not have one universal written equivalent: alternatives and usage notes exist for exactly that reason. Full lifecycle, roles, and production-field requirements: [`VOCABULARY_GOVERNANCE.md`](VOCABULARY_GOVERNANCE.md).

### Phrase mappings

`phrase_mappings[]` maps an exact ordered `gloss_sequence` (length 2–32) to reviewed Thai/English text, with its own `phrase_id`, governance fields, version, and `segmentation_evidence`. Phrase IDs and ordered gloss sequences must be unique. A published phrase mapping must reference an annotation set with `annotation_schema_version: "1.0"`, `review_status: "approved"`, reviewer ID, and review date. Production contains `[]`. This is an explicit reviewed-resource extension point, not grammar generation.

### Versioning

`vocabulary_version` changes whenever any entry or phrase mapping changes. Every caption event carries it, so a caption can be traced to the exact dictionary version that produced it. Entries or phrase mappings declaring a different version than the registry are rejected at load. `supported_versions` allows a deployment to pin accepted versions.

### Review workflow

See [`VOCABULARY_GOVERNANCE.md`](VOCABULARY_GOVERNANCE.md) and [`REGISTRY_CONTRIBUTION.md`](REGISTRY_CONTRIBUTION.md). In summary:

1. Contributor proposes a `draft` entry (`workflow_status: proposed`) with `source_reference` and `review_status: unreviewed`.
2. TSL Reviewer records linguistic review; Thai/English Translation Reviewer records translation review; Approver records authorization.
3. `workflow_status: approved` / `mapping_status: approved` / `review_status: approved` requires both review records, approval, definition, and both captions.
4. Maintainer validates and publishes (`workflow_status: published`). Only published resources are production-eligible.
5. Superseded entries become `deprecated` or `withdrawn` with a reason and are never captioned.

**The production registry currently has no entries; every real gloss resolves to `unknown_gloss`.**

## Event flow and contract additions

```text
landmark_frame ──► frame_ack                 (receipt only; never a caption)
                └► sign_prediction           (model window result; may be mock)
                       └► caption_update     (reviewed registry mapping, at most one per prediction)
```

`frame_ack` and `sign_prediction` contracts are unchanged. `caption_update` is additive within v1.0 and unchanged by Step 10:

- new status `partial_translation` (retained for compatibility; not emitted by the Step 10 resolver)
- optional `gloss_sequence`, `sequence_start`, `sequence_end`

Existing fields remain. A malformed prediction is rejected before captioning and cannot crash the WebSocket; a caption exception is contained and does not break the stream. Duplicate caption events for the same `(stream_id, window_id)` prediction on a connection are suppressed with bounded per-connection state (cleared on disconnect/stream reset). Frame acknowledgements never create captions. Non-recognition predictions create no caption event; with `INFERENCE_PROVIDER=none` neither predictions nor captions are emitted.

Example complete single-gloss caption (synthetic test values):

```json
{
  "schema_version": "1.0",
  "type": "caption_update",
  "stream_id": "stream-demo-0001",
  "window_id": 0,
  "gloss_id": "SYNTH_GREETING",
  "gloss_sequence": ["SYNTH_GREETING"],
  "thai_caption": "[ทดสอบ] ทักทาย",
  "english_caption": "[TEST] greeting",
  "caption_status": "caption_ready",
  "vocabulary_version": "0.0.1-test",
  "model_version": "mock-0",
  "confidence": 0.5,
  "prediction_timestamp_ms": 1766300000000,
  "sequence_start": 0,
  "sequence_end": 15,
  "is_mock": true,
  "usage_note": "Synthetic note for tests only."
}
```

Legacy partial sequence example (synthetic, accepted by schema/UI only): `gloss_id: null`, `gloss_sequence: ["SYNTH_GREETING", "UNKNOWN"]`, `caption_status: "partial_translation"` with only reviewed gloss text. Step 10 derivation returns `unknown_gloss` with no text instead; existing clients still validate and label a received `partial_translation` as partial and never complete.

## Frontend integration

- `transport/messageValidation.ts` validates `caption_update` including statuses, gloss sequence, sequence metadata, non-empty caption text, and status/text consistency. Malformed events are rejected without dropping the connection. Wire validation is unchanged by Step 10.
- `transport/captionHistory.ts` keeps a bounded newest-first history (max 20) with duplicate suppression: an identical caption within 3 s refreshes the timestamp and increments a repeat counter instead of appending. History retains sequence/timestamp/model/vocabulary traceability fields.
- `App.tsx` owns the in-memory session history; `CameraWorkspace` forwards events via `onCaption`.
- `CaptionPanel` shows the newest entry in separate Thai (`lang="th"`) and English (`lang="en"`) fields. Complete, legacy partial, unknown, unavailable and review-required states each have explicit text explanations. History is collapsible with timestamps and a Clear button.
- **Mock captions are hidden in the normal interface.** They appear only with the explicit `demoMode` prop (or in the developer debug statistics, labelled `MOCK`). Gloss identifiers in history are shown only with `showGlossIds`.

### Accessibility

- Thai text uses a Thai-capable font stack with `lang="th"`; English uses `lang="en"`.
- Caption regions use `aria-live="polite"`; status is communicated by text, not colour alone. Partial results are explicitly labelled, not just styled differently.
- Controls are native buttons/inputs; updates do not move focus.
- Long captions wrap (`overflow-wrap: anywhere`) and history scrolls instead of breaking the layout on small screens.

## Future multimodal compatibility

The caption engine consumes only validated `SignPredictionEvent` values (or explicit gloss sequences), never raw hand, pose, or face tensors. Future modality-specific models (Hand Encoder, Pose Encoder, Face Encoder, Multimodal Feature Fusion, Temporal Recognition Model, possible Sign Segmentation Model) stay behind the existing `ModelAdapter` interface and versioned feature-schema registry. See [`INFERENCE_ARCHITECTURE.md`](INFERENCE_ARCHITECTURE.md) for the required feature schemas, synchronization, missing-modality behavior, preprocessing consistency, signer-independent evaluation, per-modality baselines/ablations, and separate segmentation/recognition evaluation. No multimodal or segmentation model was trained or simulated, and no modality-specific fields are invented now.

## Privacy and security

- Only gloss-derived reviewed text is sent to the browser; no landmark or face data is included in caption events.
- The gloss registry and segmentation annotation schema contain no raw video, audio, landmarks, face data, or direct signer identifiers; annotations use pseudonymous IDs kept separate from access-controlled media.
- Caption history lives in page memory for the session only: no storage, no persistence, no logging of session content.
- No external translation APIs or LLM calls. Origin validation, size limits, and existing WebSocket security are unchanged.
- Configuration and registry failures fail soft: the app starts and `GET /api/caption/status` reports `registry_loaded`, version, counts, and detail.

## Testing

```bash
# Backend
cd backend && .venv/bin/python -m pytest ../tests/backend -q

# Frontend
cd frontend && npm test
cd frontend && npx eslint . && npm run typecheck

# All project checks (backend, frontend, ML synthetic)
./scripts/test_all.sh
```

Synthetic fixtures test pipeline validation, governance lifecycle/rejections, segmentation annotation validation, production sequence-caption restrictions, legacy partial handling, duplicate suppression, malformed input containment, traceability, mapping-version changes, and frontend states. These tests do not validate real recognition, segmentation, or translation quality, and no test claims linguistic validity from synthetic data.

## Known limitations / unsupported capabilities

- No verified TSL vocabulary, phrase mappings, or segmentation annotations: production resolves every real gloss to `unknown_gloss`.
- No Thai/English linguistic review has happened; translation quality cannot be evaluated until qualified TSL and translation reviewers approve sourced mappings.
- Production sequence-level captions are disabled; enabling them requires validated segmentation annotations, approved phrase mappings, and explicit project-lead approval.
- No sentence-level or continuous TSL translation, grammar, word-order transformation, or non-manual marker modelling.
- No sign segmentation or multi-gloss prediction produced by the model yet; sequence/segmentation support is specification, validation, and pipeline-ready only.
- No automatic alternative-caption selection UI (alternatives remain reviewer context).
- Mock captions exist only to test the pipeline and are hidden in normal UI.
- No real model artifact exists; recognition remains blocked as documented in `docs/INFERENCE_ARCHITECTURE.md` and `docs/DATASET_AUDIT.md`.
