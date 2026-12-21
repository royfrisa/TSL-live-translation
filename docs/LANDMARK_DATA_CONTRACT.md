# Landmark Data Contract (v1.0)

Language-neutral wire contract between the browser landmark extractor and the FastAPI backend.

| | |
|---|---|
| Version | `1.0` (`schema_version: "1.0"`) |
| TypeScript implementation | `frontend/src/transport/messageTypes.ts`, `messageValidation.ts` |
| Pydantic implementation | `backend/app/schemas/landmark_stream.py` |
| Shared fixtures | `tests/fixtures/landmark_frame_v1.json`, `frame_ack_v1.json`, `stream_error_v1.json` |
| Migration decision | [`adr/0001-landmark-streaming-protocol.md`](adr/0001-landmark-streaming-protocol.md) |

Both test suites validate the same JSON fixtures, so the two implementations cannot drift apart silently.

## Message envelope

Every message is a JSON object with `schema_version` and `type`:

| `type` | Direction | Purpose |
|---|---|---|
| `landmark_frame` | client → server | One extracted landmark frame |
| `frame_ack` | server → client | Receipt/validation acknowledgement (never a prediction) |
| `error` | server → client | A rejected message or protocol error |

## Coordinate conventions

Two coordinate spaces are carried in separate fields and are **never converted into each other**:

| Field | Space | Meaning |
|---|---|---|
| `landmarks` | normalized image space | `x`, `y` relative to the video frame (0–1; may fall slightly outside when a hand leaves the frame), `z` is a relative depth with the same scale as `x` |
| `world_landmarks` | metric 3D | `x`, `y`, `z` in metres in the model's own 3D space (hand and pose models only) |

`visibility` and `presence` are model scores in `[0, 1]` when supplied, otherwise `null`. Values are copied as reported: never inferred, defaulted, or clamped.

## Missing-value semantics

| Situation | Representation |
|---|---|
| Model did not return a confidence/visibility | `null` |
| No hand detected | `hands: []`, `detection.hand_count: 0` |
| No pose detected | `pose: null`, `detection.pose_detected: false` |
| No face detected (or face not shared) | `face: null`, `detection.face_detected: false` |
| World coordinates unavailable | `world_landmarks: null` |
| Face mesh not transmitted | `face.landmarks: null` |

An empty array is never used to mean "unknown"; `null` is used instead. A hand/pose/face with an incomplete or non-finite landmark array is dropped by the extractor rather than sent partially.

## Client → server: `landmark_frame`

| Field | Type | Constraints |
|---|---|---|
| `schema_version` | string | exactly `"1.0"` |
| `type` | string | exactly `"landmark_frame"` |
| `stream_id` | string | `^[A-Za-z0-9_-]{8,64}$`; new id per WebSocket connection |
| `sequence` | int | `>= 0`, increasing per sent frame within a stream |
| `captured_at_ms` | int | `>= 0`; Unix epoch milliseconds of capture |
| `video` | object | `width`, `height`: int `1..8192` |
| `detection` | object | `hand_count` (`0..2`), `pose_detected`, `face_detected` — must match the payload |
| `hands` | array | max 2 hands |
| `pose` | object \| null | normalized + world pose |
| `face` | object \| null | subject to consent; see privacy |

Hand object:

| Field | Type | Constraints |
|---|---|---|
| `handedness.label` | string \| null | as reported by the model (`"Left"`/`"Right"`), max 32 chars |
| `handedness.score` | float \| null | `0..1` |
| `landmarks` | array | exactly 21 normalized points |
| `world_landmarks` | array \| null | exactly 21 metric points when present |

Pose object: `landmarks` exactly 33 normalized points; `world_landmarks` exactly 33 when present.

Face object (only present with consent):

| Field | Type | Constraints |
|---|---|---|
| `landmarks` | array \| null | 1–478 normalized points; `null` unless the face mesh is explicitly enabled |
| `blendshapes` | array | max 100 `{ category_name (1–64 chars), score (0..1) }` |

Landmark point (`LandmarkPoint`):

| Field | Type | Constraints |
|---|---|---|
| `x`, `y`, `z` | float | required, finite |
| `visibility` | float \| null | `0..1` |
| `presence` | float \| null | `0..1` |

Unknown fields are rejected (`extra="forbid"` in Pydantic, explicit key checks in TypeScript).

### Minimal valid example (generated from the Pydantic schema)

```json
{
  "schema_version": "1.0",
  "type": "landmark_frame",
  "stream_id": "stream-demo-0001",
  "sequence": 0,
  "captured_at_ms": 1766300000000,
  "video": { "width": 1280, "height": 720 },
  "detection": { "hand_count": 0, "pose_detected": false, "face_detected": false },
  "hands": [],
  "pose": null,
  "face": null
}
```

A complete hand + pose frame is in [`tests/fixtures/landmark_frame_v1.json`](../tests/fixtures/landmark_frame_v1.json) (7.2 KiB compact).

## Server → client: `frame_ack`

| Field | Type | Constraints |
|---|---|---|
| `schema_version` | string | `"1.0"` |
| `type` | string | `"frame_ack"` |
| `stream_id` | string | echoes the frame's stream id |
| `acknowledged_sequence` | int | the frame's sequence for `accepted`/`duplicate`; the highest accepted sequence for `out_of_order` |
| `status` | string | `accepted`, `duplicate`, or `out_of_order` |
| `received_at_ms` | int | server receipt time, Unix epoch ms |

```json
{
  "schema_version": "1.0",
  "type": "frame_ack",
  "stream_id": "stream-demo-0001",
  "acknowledged_sequence": 42,
  "status": "accepted",
  "received_at_ms": 1766300000123
}
```

**An acknowledgement means the backend received and validated the frame. It is not a sign prediction.** No inference runs in this milestone, and the ack has no gloss, caption, or confidence fields.

## Server → client: `error`

| Field | Type | Constraints |
|---|---|---|
| `schema_version` | string | `"1.0"` |
| `type` | string | `"error"` |
| `stream_id` | string \| null | echoed only when plausible |
| `code` | string | `invalid_json`, `invalid_message`, `unsupported_schema_version`, `payload_too_large`, `unsupported_frame`, `internal_error` |
| `message` | string | short, non-technical description |
| `details` | array | `{ loc, msg, type }` only; never raw input values |

```json
{
  "schema_version": "1.0",
  "type": "error",
  "stream_id": "stream-demo-0001",
  "code": "invalid_message",
  "message": "Landmark frame failed validation.",
  "details": [
    {
      "loc": ["hands", 0, "landmarks"],
      "msg": "List should have at least 21 items after validation, not 20",
      "type": "too_short"
    }
  ]
}
```

## Privacy and data minimization

- **No video, audio, images, or recordings** are transmitted. Only structured landmarks.
- The browser sends hands and pose by default. It sends **no face data** unless the user has explicitly enabled *Share face data with backend* (off by default, separate from the on-device face visualization toggle).
- When face sharing is enabled, blendshapes are sent and the 478-point face mesh is **not** sent by default (`face.landmarks: null`).
- `detection.face_detected` is `false` whenever face data is not transmitted, so the server cannot infer a face from metadata.
- Not transmitted: the facial transformation matrix, pose segmentation masks, model confidence thresholds, processing latency, FPS, device information, or any MediaPipe internal state. Performance diagnostics stay in the browser debug panel.
- The server does not persist frames: no disk writes, no database, no raw-coordinate logging (see [`WEBSOCKET_PROTOCOL.md`](WEBSOCKET_PROTOCOL.md)).

## Compatibility

`schema_version: "0.1"` (legacy `LandmarkPacket`) is still accepted temporarily and keeps its previous `PredictionResponse` behavior. Framing-level errors (invalid JSON, binary frames, unknown versions) now use the v1 `error` message because they are version-independent. See the ADR for details and removal criteria.

## Versioning policy

- Additive, optional fields with a default may stay within `1.x` if both validators are updated together.
- Any breaking change (renamed/removed field, changed meaning, stricter required field) bumps the major version and requires an ADR.
- Update, in the same change: both implementations, the shared fixtures, both test suites, and this document.
