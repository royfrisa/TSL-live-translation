# Architecture

System overview for the TSL Live Translation MVP. Recognition and translation are **not fully implemented**: the backend has inference infrastructure awaiting a trained model, and a reviewed gloss-caption pipeline awaiting verified vocabulary. The production caption registry is empty.

## Data flow

```text
BROWSER (all vision processing)
  getUserMedia ──► <video> ──► MediaPipe Tasks Vision
                                 ├─ Hand Landmarker (2 hands)
                                 ├─ Pose Landmarker (1 pose)
                                 └─ Face Landmarker (optional)
                                        │
                                        ▼
                               LandmarkFrame (tsl-landmarks-1, internal)
                                        │
                     ┌──────────────────┼───────────────────┐
                     ▼                  ▼                   ▼
              canvas overlay      React summary      frameMapper (wire contract,
              (per frame)         (≤5 Hz)            face consent, minimization)
                                                            │
                                                            ▼
                                              streamController (10 fps cap,
                                              no queue, latest-frame-wins)
                                                            │
                                                            ▼
                                              WebSocket client (bounded
                                              reconnect, backpressure)
                                                            │
                                        ws://…/ws/landmarks  │ JSON text frames
                                                            ▼
BACKEND (FastAPI)
  Origin check ─► size limit ─► JSON parse ─► Pydantic validation
                                                        │
                                                        ▼
                                      per-connection sequence state
                                                        │
                                                        ▼
                                              frame_ack / error
```

No video, image, or audio leaves the browser. Face data is only transmitted after explicit consent.

## Frontend modules (`frontend/src/`)

| Area | Files | Responsibility |
|---|---|---|
| App shell | `App.tsx`, `main.tsx`, `config.ts` | Composition, routing-less layout, version |
| Health | `services/healthService.ts`, `hooks/useBackendHealth.ts`, `types/api.ts` | Backend reachability and model-readiness state (independent of camera/stream) |
| Camera | `camera/cameraService.ts`, `cameraErrors.ts`, `cameraTypes.ts`, `useCamera.ts` | `getUserMedia`, single-stream lifecycle, race-safe operations, device switching |
| Landmarks | `mediapipe/types.ts`, `mediapipeConfig.ts`, `mediapipeLandmarkers.ts`, `landmarkerAdapter.ts`, `convertResults.ts`, `frameScheduler.ts`, `useLandmarks.ts`, `overlayDrawing.ts` | Model init, throttled inference loop, versioned data model, canvas drawing |
| Transport | `transport/messageTypes.ts`, `messageValidation.ts`, `frameMapper.ts`, `websocketClient.ts`, `streamController.ts`, `streamTypes.ts`, `useLandmarkStream.ts` | Wire contract, consent-aware mapping, connection lifecycle, bounded sending, diagnostics |
| UI | `components/` | Presentational components only; hooks own behavior |

State separation is deliberate: **camera**, **backend health**, **model readiness**, and **transport connection** are four independent states. A missing recognition model never marks the backend or transport as broken.

## Backend modules (`backend/app/`)

| File | Responsibility |
|---|---|
| `main.py` | `create_app(settings)` factory, CORS, error handlers, router |
| `config.py` | Validated settings from environment + root `.env` |
| `errors.py` | Consistent HTTP error envelope without leaking internals |
| `api/health.py` | `GET /api/health` |
| `api/websocket.py` | Origin check, size limit, protocol 1.0 handling, legacy 0.1 compatibility |
| `schemas/landmark_stream.py` | Canonical v1.0 contract |
| `schemas/prediction.py` | `sign_prediction` event + model status |
| `schemas/caption.py` | `caption_update` event + caption registry status |
| `schemas/gloss.py` | Gloss entry, phrase mapping, governance review/approval, registry document schemas |
| `schemas/segmentation.py` | Versioned segmentation annotation schema (pseudonymous, no raw media) |
| `services/gloss_registry.py` | Versioned registry loading and validation |
| `services/segmentation_validation.py` | Segmentation annotation semantic validation (boundaries, overlaps, gloss refs, review approval) |
| `services/gloss_processor.py` | Gloss sequence validation/order preservation |
| `services/translation_resolver.py` | Approved gloss/phrase mapping resolution with default-off sequence gate |
| `services/caption_formatter.py` | Standardized caption event formatting |
| `services/caption_service.py` | Caption pipeline facade used by WebSocket |
| `schemas/landmarks.py` | Legacy 0.1 packet and prediction shapes |
| `services/inference_service.py` | Inference orchestration (mock or verified artifact; no real model yet) |

## Contracts

| Contract | Version | Where |
|---|---|---|
| Landmark stream | `1.0` | [`LANDMARK_DATA_CONTRACT.md`](LANDMARK_DATA_CONTRACT.md), [`WEBSOCKET_PROTOCOL.md`](WEBSOCKET_PROTOCOL.md) |
| Sign prediction | `1.0` | [`PREDICTION_PROTOCOL.md`](PREDICTION_PROTOCOL.md) |
| Caption update | `1.0` | [`CAPTION_ENGINE.md`](CAPTION_ENGINE.md) |
| Gloss registry | vocabulary version | `vocabulary/gloss_registry.json` |
| Internal landmark model | `tsl-landmarks-1` | `frontend/src/mediapipe/types.ts` |
| Legacy packet | `0.1` | `backend/app/schemas/landmarks.py` (temporary) |

Shared JSON fixtures in `tests/fixtures/` are validated by both the Vitest and Pytest suites to prevent cross-language drift.

## Testing layers

| Layer | Tooling | Scope |
|---|---|---|
| Backend unit/protocol | Pytest + `TestClient`/`WebSocketTestSession` | Config, HTTP errors, CORS, WebSocket validation, ordering, origin, limits |
| Frontend unit | Vitest + React Testing Library | Services, hooks, components, races, cleanup, consent |
| Contract | Shared fixtures in both suites | TS and Pydantic agreement |
| Simulated pipeline | Vitest integration test | Landmark frame → mapping → validation → send → ack → diagnostics |

Camera hardware, MediaPipe model accuracy, and device performance are **not** covered by automated tests; see the manual checklists.

## Where future work plugs in

- **Inference (Step 7)**: `backend/app/services/inference_service.py` behind the ack path; the ack contract already distinguishes receipt from recognition.
- **Recognition model (ML)**: consumes `LandmarkFrame` sequences; the wire contract preserves coordinate spaces and handedness for features.
- **Captions (Step 9–10)**: separate gloss/phrase → reviewed Thai/English registry, independent of the model; governance lifecycle and statuses documented in [`CAPTION_ENGINE.md`](CAPTION_ENGINE.md), [`VOCABULARY_GOVERNANCE.md`](VOCABULARY_GOVERNANCE.md), and [`SEGMENTATION_SPEC.md`](SEGMENTATION_SPEC.md). Production vocabulary is empty pending TSL reviewer approval; production sequence captions are disabled by default. Multi-gloss sequences are never captioned by concatenating per-gloss text.
- **Future multimodal models**: hand/pose/face encoders, fusion, temporal recognition, and possible segmentation models remain behind `ModelAdapter` and versioned feature schemas; captions consume only validated predictions (see [`INFERENCE_ARCHITECTURE.md`](INFERENCE_ARCHITECTURE.md)). No multimodal model was trained or simulated.
- **WebSocket persistence / temporal models**: intentionally absent; the backend keeps only per-connection ordering and bounded caption-dedupe state.
