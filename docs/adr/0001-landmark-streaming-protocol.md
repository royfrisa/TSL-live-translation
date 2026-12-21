# ADR 0001: Landmark streaming protocol v1.0 and legacy 0.1 compatibility

- **Status:** Accepted
- **Date:** 2026-12-21
- **Deciders:** TSL Live Translation engineering (pending project lead review)

## Context

The initial scaffold defined a WebSocket packet with `schema_version: "0.1"`, an arbitrary `landmarks: dict`, and a `PredictionResponse` that always returned `model_not_configured` (or `no_sign_detected`). No frontend client ever sent these packets, and no trained model exists.

Step 5 introduced a structured internal landmark model (`tsl-landmarks-1`) preserving normalized vs. world coordinates, handedness, visibility/presence, and optional face data. Step 6 requires a versioned, language-neutral contract with strict validation, acknowledgements, sequence ordering, face-data consent, and backpressure.

The 0.1 packet cannot express any of this: coordinates are unstructured, there is no sequence/stream identity, no ack, and the response conflates receipt with prediction status.

## Decision

1. **Introduce `schema_version: "1.0"`** as the canonical protocol on the existing `/ws/landmarks` endpoint:
   - `landmark_frame` → validated → `frame_ack` (`accepted` / `duplicate` / `out_of_order`).
   - `error` messages carry a code and sanitized details.
   - An ack never contains a prediction.
2. **Temporarily keep 0.1 support**: packets with `schema_version: "0.1"` are still validated as `LandmarkPacket` and answered with the previous `PredictionResponse` shape (`model_not_configured` / `no_sign_detected`).
3. **Transport-level errors are version-independent and now use the v1 `error` shape** (`invalid_json`, `unsupported_frame`, `unsupported_schema_version`, `payload_too_large`). Previously these were answered with the 0.1-shaped error including a `status` field. This is a deliberate, documented change: invalid JSON carries no version information, and the new shape is the permanent one.
4. **Origin validation** applies to both protocols.
5. Model inference remains a placeholder; the legacy path keeps calling it only to preserve prior behavior.

## Consequences

- Existing backend WebSocket tests for valid 0.1 packets, schema errors, and disconnects still pass unchanged.
- Tests for invalid JSON, binary frames, non-object JSON, and unknown versions were updated to the v1 error shape.
- The frontend has one client implementation (`transport/`), speaking only 1.0.
- There are two validation paths in `backend/app/api/websocket.py` until 0.1 is removed.

## Removal criteria for 0.1

Remove the legacy path (and `PredictionResponse` usage in the socket) when:
- no client sends 0.1 (the frontend never did), and
- Step 7 replaces the placeholder inference path with a real v1-compatible design.

This will be a separate, reviewed change with its own tests.

## Alternatives considered

- **Replace 0.1 immediately:** simpler, but silently breaks the documented existing contract.
- **New endpoint (`/ws/stream`):** avoids dual handling but fragments the protocol and requires config changes; no client needs it.
- **Keep 0.1-only error shape for framing errors:** preserves old tests but forces clients to parse two error dialects for the same connection.
