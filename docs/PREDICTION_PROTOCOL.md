# Prediction Protocol

Server-to-client sign-prediction events over the landmark WebSocket (`/ws/landmarks`), separate from frame acknowledgements.

Implemented by `backend/app/schemas/prediction.py`, validated on the client by `frontend/src/transport/messageValidation.ts`.

## `sign_prediction` event

| Field | Type | Constraints |
|---|---|---|
| `schema_version` | string | `"1.0"` |
| `type` | string | `"sign_prediction"` |
| `stream_id` | string | Stream that produced the window |
| `window_id` | int ≥ 0 | Increases per prediction for a stream |
| `sequence_start` / `sequence_end` | int ≥ 0 | Inclusive frame range, `end >= start` |
| `status` | string | `recognized`, `uncertain`, `no_sign_detected`, `model_not_configured`, `invalid_input` |
| `gloss_id` | string \| null | Required for `recognized`/`uncertain`, forbidden otherwise |
| `confidence` | float ∈ [0,1] \| null | Only from `predict_proba`; null when unsupported |
| `model_version` | string \| null | Adapter version |
| `latency_ms` | float ≥ 0 \| null | Preprocessing + inference time |
| `is_mock` | boolean | True for the mock provider: **not** real recognition |

Example (mock provider, from the automated integration test):

```json
{
  "schema_version": "1.0",
  "type": "sign_prediction",
  "stream_id": "stream-demo-0001",
  "window_id": 0,
  "sequence_start": 0,
  "sequence_end": 1,
  "status": "recognized",
  "gloss_id": "MOCK_GREETING",
  "confidence": 0.5,
  "model_version": "mock-0",
  "latency_ms": 0.42,
  "is_mock": true
}
```

## Semantics

- **Ack vs. prediction:** `frame_ack` = "the frame was received and validated". `sign_prediction` = "this window was classified". They are separate messages; the ack is always sent first.
- **No event without a model:** when no adapter is configured or ready, no prediction event is sent at all (the ack remains). `model_not_configured` exists in the status enum for future explicit signalling.
- **Uncertainty:** `confident` is a classifier score, not a calibrated probability of correctness. `uncertain` is only used when the artifact metadata defines a threshold validated by the ML owner; no threshold is invented.
- **Unknown signs:** there is no reliable unknown-sign detection yet. A known-gloss prediction may be wrong for an unknown sign; do not treat any prediction as authoritative.
- **No translation:** Thai/English sentences are out of scope; the event carries a gloss only, and the validator rejects translation fields.
- **Mock events** are always `is_mock: true` with `MOCK_` glosses. They must never be presented as TSL recognition.

## Ordering and isolation

Prediction events follow their ack on the same socket. Buffers are isolated per `(connection, stream_id)`; windows are non-overlapping (the buffer resets after each attempt), so the same frames are not repeatedly classified.

## Versioning

The event is part of schema `1.0` alongside the frame/ack contract. Additive optional fields are allowed within `1.x` when client and server are updated together; breaking changes require a new version and an ADR.

## Limitations

- No validated sign segmentation (fixed windows, not sign boundaries).
- No continuous TSL recognition.
- No temporal sequence model in the backend yet.
- Real model behaviour is unverified because no model artifact exists.
