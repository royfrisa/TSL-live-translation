# Bilingual Caption Engine

Isolated-sign gloss rendering: turns a validated `sign_prediction` into reviewed Thai and English caption text.

**This is not sentence-level Thai Sign Language translation.** Glosses are rendered individually from a reviewed dictionary; no grammar or sentence generation is attempted, and no LLM is used.

## Status

| Item | State |
|---|---|
| Registry schema, loader, versioning | Implemented |
| Backend caption service + event | Implemented |
| Frontend validation, bounded history, display | Implemented |
| Verified TSL vocabulary | **None available** — production registry is empty |
| Real caption validation with TSL reviewers | **Blocked** |

No real gloss meanings or translations were invented. Automated tests use `tests/fixtures/gloss_registry_test.json`, which is explicitly marked synthetic.

## Registry

Location: [`vocabulary/gloss_registry.json`](../vocabulary/gloss_registry.json) (shared, versioned), with:

- [`vocabulary/schema.json`](../vocabulary/schema.json) — documentation schema (the backend validates with Pydantic; a test keeps field names in sync).
- [`vocabulary/registry_metadata.json`](../vocabulary/registry_metadata.json) — version, review policy, provenance, entry count (validated against the registry).

Configuration: `GLOSS_REGISTRY_PATH` (defaults to the repository `vocabulary/gloss_registry.json`).

### Entry fields

| Field | Meaning |
|---|---|
| `gloss_id` | Unique identifier (duplicates are rejected) |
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

### Versioning

`vocabulary_version` changes whenever any entry changes. Every event carries it, so a caption can be traced to the exact dictionary that produced it. Entries declaring a different version than the registry are rejected at load.

### Review workflow

1. A contributor adds a `draft` entry with `source_reference` and `review_status: unreviewed`.
2. A TSL signer/interpreter reviews it → `pending_review` / `in_review`.
3. Approval sets `mapping_status: approved` **and** `review_status: approved` with reviewer information.
4. Superseded entries become `deprecated`.

**Only approved/approved entries with both captions are displayed as production captions.**

## Backend caption service

`backend/app/services/caption_service.py` maps one prediction to at most one `caption_update`:

| Registry situation | `caption_status` | Captions |
|---|---|---|
| Gloss not found | `unknown_gloss` | none |
| `mapping_status` draft/pending | `review_required` | none |
| `review_status` unreviewed/in_review | `review_required` | none |
| `review_status` rejected | `translation_unavailable` | none |
| `mapping_status` deprecated | `translation_unavailable` | none |
| Approved but Thai or English missing | `translation_unavailable` | none |
| Approved with both captions | `caption_ready` | Thai + English |

Non-recognition predictions (`no_sign_detected`, `model_not_configured`, `invalid_input`) produce no caption event. Without a loaded registry no caption event is emitted; `GET /api/caption/status` reports readiness.

Confidence is copied from the prediction and remains an **uncalibrated classifier score**, never a probability that the caption is correct.

## Event flow

```text
landmark_frame ──► frame_ack                 (receipt only)
                └► sign_prediction           (model window result; may be mock)
                       └► caption_update     (reviewed registry mapping)
```

Each event is a separate message with its own `type`. `caption_update` carries `stream_id` and `window_id` so it can be associated with its prediction. Frame acknowledgements never create captions.

Example caption event (synthetic test values, from the automated tests):

```json
{
  "schema_version": "1.0",
  "type": "caption_update",
  "stream_id": "stream-demo-0001",
  "window_id": 0,
  "gloss_id": "SYNTH_GREETING",
  "thai_caption": "[ทดสอบ] ทักทาย",
  "english_caption": "[TEST] greeting",
  "caption_status": "caption_ready",
  "vocabulary_version": "0.0.1-test",
  "model_version": "mock-0",
  "confidence": 0.5,
  "prediction_timestamp_ms": 1766300000000,
  "is_mock": true,
  "usage_note": "Synthetic note for tests only."
}
```

## Frontend integration

- `transport/messageValidation.ts` validates `caption_update` (shape, statuses, status/text consistency, no translation fields beyond the reviewed caption fields).
- `transport/captionHistory.ts` keeps a bounded newest-first history (max 20) with duplicate suppression: an identical caption within 3 s refreshes the timestamp and increments a repeat counter instead of appending.
- `App.tsx` owns the history; `CameraWorkspace` forwards events from the stream hook via `onCaption`.
- `CaptionPanel` shows the newest entry. Non-ready statuses are explained in text; history is collapsible with a Clear button and timestamps.
- **Mock captions are hidden in the normal interface.** They appear only with the explicit `demoMode` prop (or in the developer debug panel, labelled `MOCK`).

### Accessibility

- Thai text is `lang="th"` with a Thai-capable font stack; English is `lang="en"`.
- Caption regions use `aria-live="polite"`; status is communicated by text, not colour alone.
- Controls are native buttons/inputs; updates do not move focus.
- Long captions wrap (`overflow-wrap: anywhere`) and history scrolls instead of breaking the layout on small screens.

## Privacy

- Only gloss-derived reviewed text is sent to the browser; no landmark or face data is included in caption events.
- Caption history lives in page memory for the session only: no storage, no persistence, no logging of session content.

## Testing

```bash
cd backend && .venv/bin/python -m pytest ../tests/backend/test_gloss_registry.py ../tests/backend/test_caption_service.py ../tests/backend/test_caption_schema.py ../tests/backend/test_ws_caption.py -v
cd frontend && npx vitest run src/transport/captionHistory.test.ts src/components/CaptionPanel.test.tsx
```

## Known limitations

- No verified vocabulary: every real gloss is currently `unknown_gloss`.
- No Thai/English linguistic review has happened.
- No sentence-level translation or grammar.
- No alternative-caption selection UI (alternatives remain reviewer context).
- Mock captions exist only to test the pipeline.
- Real translation quality cannot be evaluated until TSL reviewers provide approved mappings.
