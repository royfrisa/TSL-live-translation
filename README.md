<div align="center">

# Thai Sign Language → Bilingual Live Captions

**`v0.1.0` · Status: In Progress**

*Bridging Thai Sign Language and bilingual text, directly in the browser.*

</div>

---

### ✦ Overview

**Thai Sign Language to Bilingual Live Captions** is a browser-first project exploring real-time Thai Sign Language (TSL) recognition. Designed with privacy and accessibility in mind, it runs visual landmark capture directly in the user's browser and pairs it with a lightweight inference service to display reviewed **Thai** and **English** captions.

---

## Current status

This repository is a **development scaffold, not a TSL translator**. It contains:

- A React + TypeScript + Vite frontend with a browser camera preview, backend connection status, bilingual caption panels, browser-side MediaPipe hand/pose/face landmark extraction with a canvas overlay, and a bounded WebSocket landmark transport with face-data consent.
- A FastAPI backend with validated configuration, a typed `/api/health` endpoint, consistent JSON error envelopes, and a `/ws/landmarks` endpoint that validates versioned landmark frames, acknowledges them, and enforces origin and size limits.
- A modular inference interface awaiting a trained, validated model: artifact loading with integrity/metadata checks, bounded per-stream temporal buffers, threaded and backpressure-limited execution, and separate prediction events (no model artifact exists yet, so no real prediction runs).
- A bilingual caption engine backed by a versioned, human-governed gloss registry. Only fully published mappings with recorded linguistic/translation review and approval are displayed; the production registry currently has no verified vocabulary. Multi-gloss sequences are never concatenated into sentence captions, sequence-level captions remain disabled by default pending validated segmentation annotations and approved phrase mappings, and unknown, unavailable, review-pending, or deprecated mappings never produce invented text.
- A lightweight API environment (no PyTorch/OpenCV) plus an optional ML dependency group.
- A GitHub Actions CI workflow running backend and frontend checks.
- No trained recognition model, no real caption vocabulary, and no third-party datasets or weights.

The system does **not** support continuous TSL translation. Do not rely on it for live interpretation or safety-critical communication.

## Architecture (MVP)

1. The browser requests camera access through `getUserMedia()` and shows a local preview.
2. MediaPipe Tasks Vision extracts hand (later pose/face) landmarks in the browser.
3. The browser sends timestamped landmark data — **not raw video** — to the backend over WebSocket.
4. FastAPI validates the payload and calls the inference service.
5. The prediction returns a gloss ID, confidence, and status (`recognized`, `uncertain`, `no_sign_detected`, `model_not_configured`).
6. A reviewed caption dictionary maps the gloss ID to Thai and English text.
7. The UI shows the captions or an explicit unknown/uncertain state.

Architectural rules: camera and landmark extraction stay in the browser; raw video is never sent to the backend by default; model inference, API transport, and translation dictionaries are separate modules; mock/demo predictions are always labelled as such.

## Repository layout

```text
backend/            FastAPI service (app/, requirements*.txt, pytest.ini)
  app/main.py       create_app() factory + ASGI `app`
  app/config.py     validated Settings (env vars + root .env)
  app/errors.py     consistent HTTP error envelope
  app/api/          health route, WebSocket route, router aggregation
  app/schemas/      Pydantic request/response models
  app/services/     inference adapter interface (placeholder)
frontend/           React + TypeScript + Vite app (unit tests colocated in src/)
  src/App.tsx          page composition (header, workspace, footer)
  src/types/api.ts     shared API types (HealthResponse, status unions)
  src/services/        healthService.ts (fetch /api/health, timeout, validation)
  src/hooks/           useBackendHealth.ts (connection + model state)
  src/camera/          cameraService.ts, cameraErrors.ts, cameraTypes.ts, useCamera.ts
  src/mediapipe/       types.ts (versioned landmark model), mediapipeConfig.ts,
                       mediapipeLandmarkers.ts (WASM + task factories),
                       landmarkerAdapter.ts, convertResults.ts, frameScheduler.ts,
                       useLandmarks.ts, overlayDrawing.ts
  src/transport/       messageTypes.ts + messageValidation.ts (wire contract 1.0),
                       frameMapper.ts (consent-aware mapping), websocketClient.ts,
                       streamController.ts (bounded latest-frame-wins),
                       streamTypes.ts, useLandmarkStream.ts
  src/components/      Header, ConnectionStatus, CameraWorkspace,
                       CameraPreview, CameraControls, CameraStatus,
                       LandmarkOverlay, LandmarkStatus, DebugPanel,
                       TransportStatus, CaptionPanel, StatusMessage
  src/styles.css       responsive stylesheet (no UI framework)
ml/                 ML pipeline workspace (data placeholders are git-ignored)
  src/tsl_ml/       canonical schema, adapters, preprocessing, features,
                    signer-independent splitting, baseline model, metrics, CLI
  configs/          dataset.yaml, training.yaml
  tests/            Pytest suite (synthetic fixtures only)
  reports/          Generated profile and split reports (synthetic demo)
tests/backend/      Pytest suite
tests/integration/  Cross-module integration tests (added in later steps)
tests/fixtures/     Shared JSON contract fixtures validated by TS and Python
docs/               Documentation (SETUP, ARCHITECTURE, DATASET_AUDIT, DATA_DICTIONARY,
                    CAPTION_ENGINE, VOCABULARY_GOVERNANCE, REGISTRY_CONTRIBUTION,
                    SEGMENTATION_SPEC, LANDMARK_DATA_CONTRACT, WEBSOCKET_PROTOCOL, ADRs)
vocabulary/         Production gloss registry (empty), schema, metadata, templates
scripts/            setup_macos.sh, test_all.sh, download_mediapipe_models.sh
.github/workflows/  CI (backend, frontend, ML jobs)
.env.example        Environment variable template (copy to .env)
```

## Backend dependencies

| File | Contents | Needed by |
|---|---|---|
| `backend/requirements.txt` | FastAPI, Uvicorn, Pydantic, pydantic-settings | Every backend environment |
| `backend/requirements-dev.txt` | Core + pytest, httpx2 | All developers and CI |
| `backend/requirements-ml.txt` | Core + numpy, pandas, scikit-learn, opencv-python, PyYAML | ML pipeline work (no deep-learning framework) |
| `backend/requirements-training.txt` | ML group + torch | Future neural sequence models only |

```bash
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt   # API + tests
backend/.venv/bin/python -m pip install -r backend/requirements-ml.txt    # ML pipeline
backend/.venv/bin/python -m pip install -r backend/requirements-training.txt  # + PyTorch
```

## Requirements

- Python **3.11.x**
- Node.js **20+** and npm
- Git
- A modern browser with camera support

## Quick start

```bash
chmod +x scripts/setup_macos.sh scripts/test_all.sh
./scripts/setup_macos.sh            # lightweight backend + frontend
./scripts/setup_macos.sh --with-ml  # also install the optional ML stack
```

Then start the backend and frontend in two terminals:

```bash
# Terminal 1 — backend (uses API_HOST / API_PORT from .env; reloads when APP_ENV=development)
cd backend && .venv/bin/python -m app

# Terminal 2 — frontend
cd frontend && npm run dev
```

Open <http://127.0.0.1:5173>. Health check: <http://127.0.0.1:8000/api/health>. API docs: <http://127.0.0.1:8000/docs>.

The setup script locates Python 3.11 (`PYTHON_BIN`, `python3.11`, or `uv`), creates `backend/.venv`, installs the lightweight backend + test dependencies (ML packages only with `--with-ml`), copies `.env.example` to `.env` when missing, and runs `npm install` in `frontend/`.

Backend configuration is read from environment variables (which override the root `.env`) and validated at startup: `APP_ENV`, `API_HOST`, `API_PORT`, and `CORS_ORIGINS`.

For manual setup, environment variables, and troubleshooting, see [`docs/SETUP.md`](docs/SETUP.md).

## Testing

```bash
./scripts/test_all.sh
```

| Check | Command |
|---|---|
| Backend tests (Pytest) | `cd backend && .venv/bin/python -m pytest` |
| Frontend lint (ESLint) | `cd frontend && npm run lint` |
| Frontend type check | `cd frontend && npm run typecheck` |
| Frontend unit tests (Vitest + Testing Library) | `cd frontend && npm test` |
| Frontend production build | `cd frontend && npm run build` |
| ML pipeline tests (synthetic) | `cd ml && ../backend/.venv/bin/python -m pytest` |

GitHub Actions runs the same checks on pushes to `main` and `agent/**` branches and on every pull request (see `.github/workflows/ci.yml`).

## Frontend

The app is a plain React + TypeScript + Vite project with no UI framework.

| Script | What it does |
|---|---|
| `npm run dev` | Start the Vite dev server on <http://127.0.0.1:5173> |
| `npm run lint` | ESLint (flat config, TypeScript + React hooks/refresh rules) |
| `npm run typecheck` | `tsc --noEmit` |
| `npm test` | Vitest + React Testing Library (run once) |
| `npm run test:watch` | Vitest in watch mode |
| `npm run build` | Type check, then production build |
| `npm run preview` | Serve the production build |

Backend integration: `healthService.ts` calls `GET ${VITE_API_BASE_URL}/api/health` with a timeout (`AbortController`), validates the response against `HealthResponse`, and distinguishes network, timeout, HTTP, invalid-response, and configuration failures. `useBackendHealth` keeps **backend connectivity** separate from **recognition-model readiness**, so `model: "not_configured"` from a healthy backend shows as “Backend: Connected / Recognition model: Not configured” rather than an outage. Only `VITE_*` values reach the browser bundle: never put secrets there.

Known frontend limitations: no MediaPipe/landmark extraction, no WebSocket client, and no recognition or caption dictionary yet. Caption panels are placeholders ready for future prediction events. Responsive behaviour is implemented with CSS media queries and documented viewport targets, but automated tests only cover DOM structure; physical-device layout (iPad, phones) requires manual verification.

### Camera

Camera access uses `navigator.mediaDevices.getUserMedia()` and is requested **only** after the user presses **Start camera**. Video stays on the device: nothing is recorded, stored, or uploaded. Camera requires a secure context (`https://` or `localhost`).

- `src/camera/cameraService.ts` — thin MediaDevices wrappers (capability check, constraints, stream request, track cleanup, device enumeration, video attach/play).
- `src/camera/cameraErrors.ts` — maps browser errors (`NotAllowedError`, `NotFoundError`, `NotReadableError`, `OverconstrainedError`, …) to typed kinds and user-facing copy; raw exceptions are never shown.
- `src/camera/useCamera.ts` — lifecycle state machine (`idle`, `requesting_permission`, `initializing`, `switching`, `active`, `error`) with a single active stream, operation IDs to discard stale async results, and track cleanup on stop/switch/error/unmount.
- `src/components/CameraPreview.tsx`, `CameraControls.tsx`, `CameraStatus.tsx` — presentation only.

Physical device compatibility has **not** been verified: automated tests use mocked camera APIs. Use [`docs/CAMERA_MANUAL_TESTING.md`](docs/CAMERA_MANUAL_TESTING.md) for the desktop/tablet/mobile checklist.

### MediaPipe landmark extraction

While the camera is active, the browser runs MediaPipe Tasks Vision (`@mediapipe/tasks-vision`, WASM bundled from the installed package) to extract hand, pose, and optional face landmarks and draws them on a canvas overlay above the preview.

- Hand Landmarker (up to 2 hands), Pose Landmarker (1 pose) run by default; Face Landmarker (1 face, blendshapes) is toggled in the UI.
- Models load independently: a failing face model never blocks hands or pose, and the camera preview always keeps working.
- Output is converted into a versioned internal model (`tsl-landmarks-1`) that preserves normalized vs. world coordinates, visibility/presence, and handedness.
- Processing is throttled (15 fps default), skips duplicate frames, never overlaps inference, and stops with the camera.
- Model assets come from the official pinned MediaPipe URLs; see [`docs/MEDIAPIPE.md`](docs/MEDIAPIPE.md) for provenance, licensing, local hosting, and performance measurement.
- This is **landmark extraction only**: no sign recognition, gloss prediction, or translation yet. Real-device behaviour is unverified; use [`docs/MEDIAPIPE_MANUAL_TESTING.md`](docs/MEDIAPIPE_MANUAL_TESTING.md). Landmark transmission is covered in the next subsection.

### Landmark streaming (WebSocket)

Structured landmark frames are streamed to the backend over `VITE_WS_URL` (`/ws/landmarks`) while the camera and at least one landmarker are active.

- Canonical contract `1.0`: [`docs/LANDMARK_DATA_CONTRACT.md`](docs/LANDMARK_DATA_CONTRACT.md); protocol and security: [`docs/WEBSOCKET_PROTOCOL.md`](docs/WEBSOCKET_PROTOCOL.md); migration: [`docs/adr/0001-landmark-streaming-protocol.md`](docs/adr/0001-landmark-streaming-protocol.md).
- The backend validates each frame and replies with a `frame_ack`. An acknowledgement is **not** a sign prediction; no inference runs yet.
- Only structured landmarks are sent (never video). Face data is transmitted only after explicit opt-in (off by default), separate from the on-device face visualization toggle.
- Bounded, latest-frame-wins sending at 10 fps by default (independent of the 15 fps extraction cap), with dropped/sent/acknowledged counters.
- Origin validation, a configurable message-size limit (256 KiB default), and bounded reconnects (5 attempts).
- Nothing is persisted server-side and raw landmark coordinates are never logged.

## ML pipeline

Thai Sign Language recognition research lives in `ml/`. **No real dataset is used yet**: permissions for both candidate datasets are unresolved, so nothing has been trained on real TSL data and no accuracy is claimed.

- [`docs/DATASET_AUDIT.md`](docs/DATASET_AUDIT.md) — TSL-ONE and NECTEC sources, licensing evidence, compatibility, outstanding questions.
- [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) — canonical sample format, masks, manifest, features, artifact metadata.
- `ml/src/tsl_ml/` — canonical schema, adapters (live contract / TSL-ONE / synthetic), preprocessing, temporal features, signer-independent splits with leakage checks, baseline model, metrics, CLI.
- `ml/reports/` — profile and split reports, generated from **synthetic demo data** and labelled as such.

```bash
# from the repository root, after installing backend/requirements-ml.txt
cd ml && ../backend/.venv/bin/python -m pytest        # 96+ synthetic unit tests
PYTHONPATH=src ../backend/.venv/bin/python -m tsl_ml.cli profile --output reports/dataset_profile.md
PYTHONPATH=src ../backend/.venv/bin/python -m tsl_ml.cli split --seed 42 --output reports/split_report.md
```

Isolated-sign recognition only: a gloss-level classifier is not continuous TSL translation, and any future model needs Deaf-community and TSL linguistic review before accessibility claims.

## Inference

The backend has a model-serving layer but **no trained model**: dataset licensing is unresolved, so `INFERENCE_PROVIDER` defaults to `none` and no sign is recognized. A configured model would emit separate `sign_prediction` events (never translation) alongside frame acknowledgements.

- [`docs/INFERENCE_ARCHITECTURE.md`](docs/INFERENCE_ARCHITECTURE.md) — components, readiness gate, concurrency, configuration.
- [`docs/MODEL_ARTIFACT_FORMAT.md`](docs/MODEL_ARTIFACT_FORMAT.md) — versioned artifact metadata, checksum, security.
- [`docs/PREDICTION_PROTOCOL.md`](docs/PREDICTION_PROTOCOL.md) — event schema and semantics.

`GET /api/model/status` reports readiness. The mock provider exists only to test the pipeline and is always labelled `is_mock`.

## Captions

Validated predictions can be rendered as reviewed bilingual captions through the versioned gloss registry (`vocabulary/gloss_registry.json`). This is isolated-sign gloss rendering, **not** sentence translation.

- Only entries approved by both mapping and review produce captions; draft, pending, deprecated, or incomplete entries produce explicit non-caption statuses.
- Unknown glosses are never replaced by invented translations.
- Mock predictions are hidden from the normal caption interface.
- The registry has **no verified TSL vocabulary yet**, so real caption validation is blocked pending TSL signer/interpreter review.
- Details: [`docs/CAPTION_ENGINE.md`](docs/CAPTION_ENGINE.md). `GET /api/caption/status` reports registry readiness.

## MVP scope boundaries

**In scope:** browser camera capture, browser-side MediaPipe landmarks, landmark WebSocket communication, baseline isolated-sign recognition, Thai/English reviewed captions, explicit unknown/uncertain states, signer-independent evaluation.

**Out of scope for Phase 1:** continuous TSL-to-sentence translation, ESP32, wearable cameras, smart glasses, audio output, hardware integrations, production accuracy or latency claims.

## Development rules

- Every development step is tested, reviewed, committed, and pushed to the `agent/tsl-mvp-foundation` branch (never directly to `main`).
- Agree on the landmark feature schema before training and inference work diverge.
- Split training, validation, and test data by signer wherever possible.
- Do not commit raw videos, identifiable recordings, private labels, credentials, or large model files.
- Never treat a model confidence score as proof of linguistic correctness.
- Include TSL signers / Deaf-community reviewers in vocabulary, caption, and usability decisions.
- Verify dataset licenses and consent terms before using any third-party data; do not use research datasets commercially unless their licenses permit it.

## Useful links

- [TSL-ONE dataset](https://tsl-one.github.io/)
- [NECTEC Thai Sign Language annotation dataset](https://opend-portal.nectec.or.th/en/dataset/tsl)
- [MediaPipe Tasks Vision](https://developers.google.com/edge/mediapipe/solutions/vision/overview)
- [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/)
- [React](https://react.dev/)
- [Vite](https://vite.dev/)
- [PyTorch](https://pytorch.org/)

---

<div align="center">
  <sub>Built with focus on community-reviewed accuracy and privacy-first design.</sub>
</div>
