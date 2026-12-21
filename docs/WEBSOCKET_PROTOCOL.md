# WebSocket Protocol

Runtime protocol for sending browser-extracted landmarks to the FastAPI backend.

- Endpoint: `ws://<host>:<port>/ws/landmarks` (`VITE_WS_URL` in the frontend)
- Payload contract: [`LANDMARK_DATA_CONTRACT.md`](LANDMARK_DATA_CONTRACT.md)
- Backend implementation: `backend/app/api/websocket.py`
- Frontend implementation: `frontend/src/transport/`

## Handshake and Origin policy

The server checks the `Origin` header **before accepting** the connection:

- Origins must exactly match an entry in `CORS_ORIGINS` (scheme, host, port; no wildcards/paths). Unauthorized origins are closed with code `1008` during the handshake.
- A **missing** Origin is allowed only while `WS_ALLOW_MISSING_ORIGIN=true` (default, for local CLI diagnostics). Set it to `false` outside local development.

Origin validation protects against a malicious web page opening a socket from the user's browser. It is **not authentication**: non-browser clients can spoof `Origin`.

## Connection and stream lifecycle

1. The browser opens the socket (only while the camera and at least one landmarker are active).
2. On `open`, the client generates a new `stream_id` for that connection.
3. Sequences start at `0` for the stream and increase by one for every **sent** frame.
4. On disconnect (network loss, tab close, camera stop), the client clears pending state. A reconnect opens a **new stream** with a new `stream_id` and `sequence` restarting at `0`.
5. **No replay**: video-derived frames are never queued across connections; only the latest frame is ever a send candidate.
6. Server-side ordering state is per connection and per `stream_id`, held in memory only, and discarded when the socket closes.

Client reconnection is bounded: up to 5 attempts with exponential backoff (500 ms → 8 s). A server policy close (`1008`) is not retried.

## Ordering semantics

The server keeps the highest accepted `sequence` per stream:

| Situation | Ack `status` | `acknowledged_sequence` |
|---|---|---|
| First frame, or `sequence > last` | `accepted` | the frame's sequence |
| `sequence == last` | `duplicate` | the frame's sequence |
| `sequence < last` | `out_of_order` | the highest accepted sequence |

Frames with `sequence > last + 1` are accepted (gap) because the client intentionally drops frames under load. Ordering is scoped to a connection: a new connection or new `stream_id` starts fresh.

## Backpressure

- The frontend sends at most `10 fps` by default (`DEFAULT_STREAM_MAX_FPS`), independent of the 15 fps MediaPipe processing cap. Rationale: enough temporal detail for sign dynamics at lower network/CPU cost; provisional and configurable.
- No application queue exists. A frame is sent only when connected, the interval elapsed, and `WebSocket.bufferedAmount <= 64 KiB`. Otherwise it is **dropped and counted**; the next (newest) frame is sent when capacity returns (latest-frame-wins).
- Dropped, sent, acknowledged, invalid, payload-size, and ack-latency counters are visible in the UI (summary) and the debug panel (details).
- Sends are synchronous on an ordered socket; there are no overlapping sends.

## Size limits

- `WS_MAX_MESSAGE_BYTES` (default `262144`, 256 KiB, configurable) is enforced by the app before parsing. Oversized messages get a `payload_too_large` error and the connection is closed with code `1009`.
- Measured sizes: a full hand + pose frame is 7.2 KiB; the worst allowed payload (2 hands + pose + 478 face landmarks + 100 blendshapes with scores) is 49.6 KiB, leaving ~5× margin.
- Uvicorn's `ws_max_size` is the memory-level guard; configure it in deployment as well.

## Error responses

Errors are sent as `type: "error"` messages and normally keep the connection open:

| `code` | Cause |
|---|---|
| `invalid_json` | Text frame is not valid JSON |
| `invalid_message` | Not an object, or contract validation failed |
| `unsupported_schema_version` | `schema_version` is not `1.0` (or legacy `0.1`) |
| `payload_too_large` | Exceeds `WS_MAX_MESSAGE_BYTES` (connection then closes) |
| `unsupported_frame` | Binary frame |
| `internal_error` | Unexpected server failure |

Validation `details` contain only `loc`, `msg`, and `type`; raw input values are never echoed. Internal exception text is never sent to the client.

## Privacy, logging and storage

- Frames are **not persisted**: no disk, database, or file writes.
- Raw landmark coordinates, face landmarks, and blendshape arrays are **not logged**. Only lifecycle messages (accept/close) are emitted.
- In-memory state per connection is bounded: one `stream_id`, one last sequence, and the socket buffer.
- No inference runs in this milestone; no prediction is ever fabricated.

## Security limitations (current)

- No authentication or authorization beyond the Origin check.
- No per-client rate limiting beyond the app-level send cap and message-size limit.
- Intended for local development; do not expose publicly without adding auth, TLS (`wss://`), and rate limiting.

## Local testing

Backend tests (protocol, origin, limits, ordering):

```bash
cd backend && .venv/bin/python -m pytest ../tests/backend/test_landmark_stream.py -v
```

Manual exchange with the backend running:

```bash
# Terminal 1
cd backend && .venv/bin/python -m app

# Terminal 2 (any WebSocket CLI, e.g. websocat)
websocat ws://127.0.0.1:8000/ws/landmarks
# paste the minimal frame from docs/LANDMARK_DATA_CONTRACT.md
# expect: {"schema_version":"1.0","type":"frame_ack",...}
```

Frontend transport tests: `cd frontend && npx vitest run src/transport`.

Example exchange:

```text
client: {"schema_version":"1.0","type":"landmark_frame","stream_id":"stream-demo-0001","sequence":0,...}
server: {"schema_version":"1.0","type":"frame_ack","stream_id":"stream-demo-0001","acknowledged_sequence":0,"status":"accepted","received_at_ms":1766300000123}
client: {... same "sequence":0 ...}
server: {..., "acknowledged_sequence":0, "status":"duplicate", ...}
```
