# Bilingual Gloss & Caption Engine

Deterministic gloss-to-caption layer: validates a prediction's gloss content, resolves reviewed Thai and English mappings from a versioned registry, and emits a standardized `caption_update`.

**This is not sentence-level Thai Sign Language translation.** A gloss labels a sign or linguistic unit; it is not a word in a sentence. TSL grammar, spatial structure, non-manual markers, and context are not modelled here. No LLM, grammar rules, or word-for-word sentence generation are used. Only explicitly reviewed gloss or phrase mappings stored in the registry can produce text.

## Status

| Item | State |
|---|---|
| Pipeline (`GlossProcessor → TranslationResolver → CaptionFormatter`) | Implemented |
| Registry schema, versioning, phrase-mapping extension point | Implemented |
| Backend service, WebSocket event, duplicate suppression | Implemented |
| Frontend validation, bounded history, caption display | Implemented |
| Verified TSL vocabulary and phrase mappings | **None available** — production registry is empty |
| Real caption validation with TSL reviewers | **Blocked** |

No real gloss meanings or translations were invented. Automated tests use `tests/fixtures/gloss_registry_test.json`, which is explicitly marked synthetic; its Thai/English strings are placeholders only.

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
  │  exact approved phrase mapping first, else per-gloss entries
  │  explicit complete / partial / unavailable / review / unknown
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
- Resolves an exact ordered phrase mapping first when registered. An existing but unapproved/draft/pending phrase mapping produces an explicit review/unavailable status and does **not** silently fall back to per-gloss captions.
- Otherwise resolves each gloss through the approved gloss entries in order.
- Mixed sequences with at least one complete reviewed gloss and at least one unresolved gloss return `partial`, never `complete`.
- Carries the registry `vocabulary_version` for mapping traceability.
- Missing Thai, missing English, deprecated, rejected, draft, pending and unreviewed mappings produce explicit non-caption results.

### CaptionFormatter

Statuses:

| Resolution | `caption_status` | Caption fields |
|---|---|---|
| Complete reviewed mapping | `caption_ready` | Thai + English |
| Some reviewed glosses in a sequence, others unresolved | `partial_translation` | Only reviewed subset, explicitly partial |
| Gloss not in registry | `unknown_gloss` | none |
| Draft/pending/unreviewed mapping | `review_required` | none |
| Deprecated/rejected/incomplete mapping | `translation_unavailable` | none |

`partial_translation` is never presented as a complete translation. Other non-ready statuses carry no caption text.

Traceability fields copied from the source prediction: `stream_id`, `window_id`, `gloss_id` / `gloss_sequence`, `sequence_start`, `sequence_end`, `model_version`, `confidence`, `prediction_timestamp_ms`, `is_mock`, plus registry `vocabulary_version` and reviewer `usage_note`. Confidence remains an **uncalibrated classifier score**, not a probability that the caption is correct.

## Registry

Location: [`vocabulary/gloss_registry.json`](../vocabulary/gloss_registry.json) (shared, versioned), with:

- [`vocabulary/schema.json`](../vocabulary/schema.json) — documentation schema (Pydantic validates at runtime; a backend test compares field names).
- [`vocabulary/registry_metadata.json`](../vocabulary/registry_metadata.json) — version, review policy, provenance, entry count and phrase mapping count (validated against the registry).

Configuration: `GLOSS_REGISTRY_PATH` (defaults to the repository `vocabulary/gloss_registry.json`).

### Entry fields

| Field | Meaning |
|---|---|
| `gloss_id` | Unique identifier (duplicates rejected) |
| `display_name` | Human-readable name |
| `thai_caption`, `english_caption` | Reviewed equivalents (may be null) |
| `usage_note` | Context for reviewers; shown separately, never merged into the caption |
| `mapping_status` | `draft`, `pending_review`, `approved`, `deprecated` |
| `review_status` | `unreviewed`, `in_review`, `approved`, `rejected` |
| `vocabulary_version` | Must equal the registry version |
| `source_reference` | Provenance of the mapping |
| `reviewer` | Name/role/date where appropriate |
| `alternatives[]` | Contextual alternatives with Thai, English, and context |

A sign need not have one universal written equivalent: alternatives and usage notes exist for exactly that reason.

### Phrase mappings (future-ready extension)

`phrase_mappings[]` maps an exact ordered `gloss_sequence` (length 2–32) to reviewed Thai/English text, with its own `phrase_id`, statuses, reviewer and version. Phrase IDs and ordered gloss sequences must be unique. Production contains `[]`. This is an explicit reviewed-resource extension point, not grammar generation.

### Versioning

`vocabulary_version` changes whenever any entry or phrase mapping changes. Every caption event carries it, so a caption can be traced to the exact dictionary version that produced it. Entries or phrase mappings declaring a different version than the registry are rejected at load. `supported_versions` allows a deployment to pin accepted versions.

### Review workflow

1. A contributor adds a `draft` entry with `source_reference` and `review_status: unreviewed`.
2. A TSL signer/interpreter reviews it → `pending_review` / `in_review`.
3. Approval sets `mapping_status: approved` **and** `review_status: approved` with reviewer information.
4. Superseded entries become `deprecated`.

**Only approved/approved entries with both captions are displayed as production captions.** The production registry currently has no entries; every real gloss resolves to `unknown_gloss`.

## Event flow and contract additions

```text
landmark_frame ──► frame_ack                 (receipt only; never a caption)
                └► sign_prediction           (model window result; may be mock)
                       └► caption_update     (reviewed registry mapping, at most one per prediction)
```

`frame_ack` and `sign_prediction` contracts are unchanged. `caption_update` is additive within v1.0:

- new status `partial_translation`
- optional `gloss_sequence`, `sequence_start`, `sequence_end`

Existing fields remain. A malformed prediction is rejected before captioning and cannot crash the WebSocket; a caption exception is contained and does not break the stream. Duplicate caption events for the same `(stream_id, window_id)` prediction on a connection are suppressed with bounded per-connection state (cleared on disconnect/stream reset). Frame acknowledgements never create captions. Non-recognition predictions create no caption event; with `INFERENCE_PROVIDER=none` neither predictions nor captions are emitted.

Example complete caption (synthetic test values):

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

Partial sequence example (synthetic): `gloss_id: null`, `gloss_sequence: ["SYNTH_GREETING", "UNKNOWN"]`, `caption_status: "partial_translation"`, only the reviewed gloss text present. The UI labels it as partial and never as a complete caption.

## Frontend integration

- `transport/messageValidation.ts` validates `caption_update` including statuses, gloss sequence, sequence metadata, non-empty caption text, and status/text consistency. Malformed events are rejected without dropping the connection.
- `transport/captionHistory.ts` keeps a bounded newest-first history (max 20) with duplicate suppression: an identical caption within 3 s refreshes the timestamp and increments a repeat counter instead of appending. History retains sequence/timestamp/model/vocabulary traceability fields.
- `App.tsx` owns the in-memory session history; `CameraWorkspace` forwards events via `onCaption`.
- `CaptionPanel` shows the newest entry in separate Thai (`lang="th"`) and English (`lang="en"`) fields. Complete, partial, unknown, unavailable and review-required states each have explicit text explanations. History is collapsible with timestamps and a Clear button.
- **Mock captions are hidden in the normal interface.** They appear only with the explicit `demoMode` prop (or in the developer debug statistics, labelled `MOCK`). Gloss identifiers in history are shown only with `showGlossIds`.

### Accessibility

- Thai text uses a Thai-capable font stack with `lang="th"`; English uses `lang="en"`.
- Caption regions use `aria-live="polite"`; status is communicated by text, not colour alone. Partial results are explicitly labelled, not just styled differently.
- Controls are native buttons/inputs; updates do not move focus.
- Long captions wrap (`overflow-wrap: anywhere`) and history scrolls instead of breaking the layout on small screens.

## Future multimodal compatibility

The caption engine consumes only validated `SignPredictionEvent` values (or explicit gloss sequences), never raw hand, pose, or face tensors. Future modality-specific models (Hand Encoder, Pose Encoder, Face Encoder, Multimodal Feature Fusion, Temporal Recognition Model) stay behind the existing `ModelAdapter` interface, which hides feature extraction and model internals. A multimodal provider can be registered as another adapter/feature schema; once its output is validated into the existing prediction event, the caption pipeline requires no redesign. If recognition later emits an ordered multi-gloss sequence, the documented additive `gloss_sequence` / sequence metadata path and `caption_for_sequence` are already available; no modality-specific fields are invented now and caption logic remains independent of recognition.

## Privacy and security

- Only gloss-derived reviewed text is sent to the browser; no landmark or face data is included in caption events.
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

Synthetic fixtures test pipeline validation, phrase/partial handling, duplicate suppression, malformed input containment, traceability, mapping-version changes, and frontend states. These tests do not validate real recognition or translation quality.

## Known limitations / unsupported capabilities

- No verified TSL vocabulary or phrase mappings: production currently resolves every real gloss to `unknown_gloss`.
- No Thai/English linguistic review has happened; translation quality cannot be evaluated until TSL reviewers approve mappings.
- No sentence-level or continuous TSL translation, grammar, word-order transformation, or non-manual marker modelling.
- No sign segmentation or multi-gloss prediction produced by the model yet; sequence support is pipeline-ready only.
- No automatic alternative-caption selection UI (alternatives remain reviewer context).
- Mock captions exist only to test the pipeline and are hidden in normal UI.
- No real model artifact exists; recognition remains blocked as documented in `docs/INFERENCE_ARCHITECTURE.md`.
