# Development Setup

This guide sets up the TSL Live Translation MVP for local development.

## Requirements

- Python 3.11.x (backend)
- Node.js 20 or newer and npm (frontend)
- Git
- A modern browser with camera support (Chrome, Edge, Safari, Firefox)
- macOS 13+ for the automated setup script; Linux and Windows can follow the manual steps

## Backend dependency groups

The backend keeps the API runtime lightweight so it can start without downloading the ML stack.

| File | Contents | Who needs it |
|---|---|---|
| `backend/requirements.txt` | `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings` | Every backend environment |
| `backend/requirements-dev.txt` | Core runtime + `pytest`, `httpx2` (test client) | Every developer and CI |
| `backend/requirements-ml.txt` | Core runtime + `numpy`, `pandas`, `scikit-learn`, `opencv-python`, `PyYAML` | ML pipeline (no deep-learning framework) |
| `backend/requirements-training.txt` | ML group + `torch` | Future neural sequence models only |

The API and its tests never import the ML packages. Install the ML group only when you need it:

```bash
backend/.venv/bin/python -m pip install -r backend/requirements-ml.txt
```

## One-command setup (macOS / Linux)

```bash
chmod +x scripts/setup_macos.sh scripts/test_all.sh
./scripts/setup_macos.sh            # core backend + frontend (lightweight, no torch/opencv)
./scripts/setup_macos.sh --with-ml  # also install the optional ML stack
```

The script:

1. Checks Node.js >= 20.
2. Finds Python 3.11 (`PYTHON_BIN`, then `python3.11`, then `uv python install 3.11` if `uv` is available).
3. Creates `backend/.venv` and installs `backend/requirements-dev.txt`.
4. Installs `backend/requirements-ml.txt` only when `--with-ml` is passed.
5. Copies `.env.example` to `.env` if `.env` does not exist.
6. Runs `npm install` in `frontend/`.

If Python 3.11 is missing and `uv` is not installed:

```bash
brew install python@3.11
export PATH="$(brew --prefix python@3.11)/bin:$PATH"
./scripts/setup_macos.sh
```

## Manual setup

### Backend

```bash
# From the repository root, with Python 3.11 available as python3.11
python3.11 -m venv backend/.venv
source backend/.venv/bin/activate        # Windows: backend\.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements-dev.txt   # add -r backend/requirements-ml.txt for ML work
```

### Frontend

```bash
cd frontend
npm install
```

### Environment variables

Copy the template and adjust as needed:

```bash
cp .env.example .env
```

| Variable | Used by | Default | Purpose |
|---|---|---|---|
| `VITE_API_BASE_URL` | Frontend | `http://127.0.0.1:8000` | Backend HTTP base URL |
| `VITE_WS_URL` | Frontend | `ws://127.0.0.1:8000/ws/landmarks` | Backend WebSocket endpoint |
| `VITE_MEDIAPIPE_MODEL_BASE_URL` | Frontend | unset (official URLs) | Base path for self-hosted model files, e.g. `/models` |
| `VITE_MEDIAPIPE_HAND_MODEL_URL` | Frontend | unset | Per-model override for the hand model |
| `VITE_MEDIAPIPE_POSE_MODEL_URL` | Frontend | unset | Per-model override for the pose model |
| `VITE_MEDIAPIPE_FACE_MODEL_URL` | Frontend | unset | Per-model override for the face model |
| `WS_MAX_MESSAGE_BYTES` | Backend | `262144` | Maximum WebSocket message size (bytes) |
| `WS_ALLOW_MISSING_ORIGIN` | Backend | `true` | Allow origin-less clients (set `false` outside local dev) |
| `INFERENCE_PROVIDER` | Backend | `none` | `none`, `mock`, or `artifact` |
| `MODEL_ARTIFACT_DIR` | Backend | unset | Verified artifact directory (required for `artifact`) |
| `MODEL_VERSION_EXPECTED` | Backend | unset | Optional exact model version pin |
| `ML_SRC_PATH` | Backend | unset | `ml/src` for shared feature extraction parity |
| `INFERENCE_WINDOW_FRAMES` | Backend | `16` | Frames per prediction window |
| `INFERENCE_MIN_FRAMES` | Backend | `8` | Minimum frames before a window is ready |
| `INFERENCE_MAX_BUFFER_FRAMES` | Backend | `32` | Buffer bound per stream |
| `INFERENCE_MAX_SESSIONS` | Backend | `16` | Concurrent stream sessions |
| `INFERENCE_SESSION_TTL_SECONDS` | Backend | `120` | Idle session expiry |
| `INFERENCE_MAX_CONCURRENT` | Backend | `2` | In-flight windows before dropping |
| `INFERENCE_MAX_WORKERS` | Backend | `1` | Model worker threads |
| `GLOSS_REGISTRY_PATH` | Backend | `vocabulary/gloss_registry.json` | Gloss registry location |
| `APP_ENV` | Backend | `development` | `development`, `test`, or `production` |
| `API_HOST` | Backend | `127.0.0.1` | Bind host for `python -m app` |
| `API_PORT` | Backend | `8000` | Bind port for `python -m app` |
| `CORS_ORIGINS` | Backend | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated exact browser origins allowed by CORS |

Notes:

- Vite is configured with `envDir: ".."`, so it reads `VITE_*` values from the repository-root `.env` file.
- Backend variables are loaded and validated by `backend/app/config.py` (Pydantic Settings). Process environment variables override `.env` values. Invalid values (unknown `APP_ENV`, non-numeric `API_PORT`, `*` or malformed `CORS_ORIGINS`) stop startup with a validation error instead of being silently ignored.
- Never commit `.env`; only `.env.example` is tracked.

## Running the app

Terminal 1 — backend (reads `API_HOST` / `API_PORT` from configuration; auto-reloads when `APP_ENV=development`):

```bash
cd backend
.venv/bin/python -m app
```

Equivalent explicit command:

```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Health check: <http://127.0.0.1:8000/api/health>
- Interactive API docs: <http://127.0.0.1:8000/docs>

Terminal 2 — frontend:

```bash
cd frontend
npm run dev
```

Open <http://127.0.0.1:5173>.

## Backend structure and API conventions

```text
backend/app/
  main.py          create_app() factory + module-level `app = create_app()`
  config.py        validated Settings (env vars + root .env)
  errors.py        HTTP error handlers (consistent error envelope)
  __main__.py      `python -m app` development runner
  api/
    router.py      aggregates HTTP + WebSocket routes
    health.py      GET /api/health
    websocket.py   WS  /ws/landmarks
  schemas/         Pydantic request/response models
  services/        model inference interface (placeholder adapter)
```

- **Health**: `GET /api/health` returns `{"status","service","version","environment","model"}`. `model` is `"not_configured"` until a validated model is integrated.
- **HTTP errors**: every non-2xx response uses `{"error": {"code", "message", "details"?}}`. Validation errors return `422` with `code: "validation_error"` and sanitized `loc`/`msg`/`type` details; internal exceptions return a generic `500` without stack traces or internal messages.
- **WebSocket** `/ws/landmarks`: accepts JSON text frames shaped as `LandmarkPacket` (`schema_version` `"0.1"`). Valid packets receive a `PredictionResponse` (`no_sign_detected` when no hand is tracked, `model_not_configured` until a model is supplied). Invalid JSON, non-object JSON, binary frames, and schema violations receive a `WebSocketErrorResponse` (`type: "error"`, `status: "invalid_packet"`) and keep the connection open. A failing inference adapter produces `status: "internal_error"` without dropping the stream. Closing the socket ends the handler cleanly.

## Frontend structure

```text
frontend/src/
  main.tsx           React entry point
  App.tsx            page composition: Header, workspace, error state, footer
  config.ts          APP_VERSION (injected from package.json by Vite)
  types/api.ts       HealthResponse + connection/model/error unions
  services/
    healthService.ts GET /api/health client: URL joining, AbortController timeout,
                     response validation, typed HealthCheckError
  hooks/
    useBackendHealth.ts  connection + model state, mount fetch, abort on unmount, retry
  camera/
    cameraTypes.ts       CameraState union, CameraDevice, busy/active helpers
    cameraErrors.ts      browser error -> CameraErrorKind + user-facing copy
    cameraService.ts     getUserMedia wrappers, constraints, track cleanup,
                         device enumeration, video attach/play
    useCamera.ts         lifecycle hook: single stream, race-safe operations,
                         device list, stop/switch/retry/select
  mediapipe/
    types.ts             versioned internal landmark model (tsl-landmarks-1)
    mediapipeConfig.ts   pinned model URLs, env overrides, FPS cap
    mediapipeLandmarkers.ts WASM fileset (bundled) + real task factories
    landmarkerAdapter.ts independent init, detection isolation, cleanup
    convertResults.ts    result -> internal model conversion + validation
    frameScheduler.ts    rVFC/rAF frame source + process/skip decision
    useLandmarks.ts      init, throttled loop, stats, subscribe, cleanup
    overlayDrawing.ts    object-fit cover mapping + canvas rendering
  transport/
    messageTypes.ts      TS mirror of contract 1.0 (frame, ack, error)
    messageValidation.ts runtime validation of frames and server messages
    frameMapper.ts       LandmarkFrame -> wire message; face consent/minimization
    websocketClient.ts   connection state machine, bounded reconnect, backpressure
    streamController.ts  rate cap, no queue, counters, ack latency
    streamTypes.ts       connection state, stream statistics, defaults
    useLandmarkStream.ts binds landmarks + client/controller to React
  components/
    Header.tsx           brand, description, status indicators, versions
    ConnectionStatus.tsx backend connection and model readiness badges
    CameraWorkspace.tsx  owns camera + landmark hooks; composes the workspace
    CameraPreview.tsx    presentational <video> + overlay slot + placeholder
    CameraControls.tsx   start/stop/switch/retry buttons + device selector
    CameraStatus.tsx     camera state badge and message
    LandmarkOverlay.tsx  canvas overlay subscribed to landmark frames
    LandmarkStatus.tsx   per-model status, detections, fps/latency
    TransportStatus.tsx  WebSocket state, sent/acked/dropped, reconnect
    DebugPanel.tsx       developer stats + latest frame JSON copy
    CaptionPanel.tsx     Thai/English caption areas + inactive-recognition notice
    StatusMessage.tsx    accessible inline notice (alert/status roles)
  styles.css         responsive stylesheet (desktop, tablet, mobile breakpoints)
  test/setup.ts      jest-dom matchers + RTL cleanup
  test/cameraMocks.ts mocked MediaStream/track and navigator.mediaDevices helpers
  test/landmarkFixtures.ts synthetic MediaPipe results and landmark frames
```

Camera notes:

- Camera permission is requested **only** after an explicit user action (Start/Retry), never on page load.
- Browsers require a **secure context** for camera access: `https://` or `http://localhost` / `http://127.0.0.1`.
- Constraints use `ideal` values (1280×720, flexible frame rate), front camera by default, `audio: false`; a selected device uses `deviceId: { exact }`.
- The hook keeps exactly one active stream. Stale async results are discarded via operation IDs and their tracks stopped; every exit path (stop, switch, error, track end, unmount) calls `track.stop()` and clears `video.srcObject`.
- No video is recorded, stored, or sent to the backend. Only landmark data will be transmitted in a later step.
- Real-device compatibility is unverified: automated tests mock the camera APIs. Use [`CAMERA_MANUAL_TESTING.md`](CAMERA_MANUAL_TESTING.md) for the device matrix.

## MediaPipe landmark extraction

While the camera runs, MediaPipe Tasks Vision extracts hand/pose/optional face landmarks in the browser and draws them over the preview.

- The WASM runtime is bundled from the installed `@mediapipe/tasks-vision` package (Vite `?url`), so no unpinned CDN is used.
- Model assets default to the official pinned URLs. Optional local hosting:

```bash
./scripts/download_mediapipe_models.sh
# then set VITE_MEDIAPIPE_MODEL_BASE_URL=/models in .env
```

- Face landmarks are off by default (UI toggle) because they cost extra processing.
- Processing is capped at 15 fps, skips duplicate frames, and never overlaps inference. The debug panel (UI toggle) shows measured init time, average latency, FPS, detection rates, and device information.
- Details: [`MEDIAPIPE.md`](MEDIAPIPE.md). Manual device checklist: [`MEDIAPIPE_MANUAL_TESTING.md`](MEDIAPIPE_MANUAL_TESTING.md).

## Landmark streaming

While the camera and at least one landmarker are active, structured landmark frames are streamed to the backend over `VITE_WS_URL` (`/ws/landmarks`) and acknowledged.

- Contract: [`LANDMARK_DATA_CONTRACT.md`](LANDMARK_DATA_CONTRACT.md). Protocol, origin policy, limits, backpressure: [`WEBSOCKET_PROTOCOL.md`](WEBSOCKET_PROTOCOL.md). Migration: [`adr/0001-landmark-streaming-protocol.md`](adr/0001-landmark-streaming-protocol.md).
- An acknowledgement (`frame_ack`) only confirms receipt and validation; no sign recognition runs.
- No video is transmitted. Face data is sent only after the explicit *Share face data with backend* opt-in (off by default); face visualization on the device is a separate toggle.
- The server enforces Origin allow-listing (`CORS_ORIGINS`), a message-size limit (`WS_MAX_MESSAGE_BYTES`), sequence ordering, and per-connection state that is discarded on disconnect. Nothing is persisted and raw coordinates are not logged.
- Test it:

```bash
cd backend && .venv/bin/python -m pytest ../tests/backend/test_landmark_stream.py -v
cd frontend && npx vitest run src/transport
```

Component responsibilities:

- **Header** shows the project name, description, connection/model indicators, and frontend/API versions (API version only when connected).
- **ConnectionStatus** renders two independent badges: `Backend: Connecting|Connected|Unavailable` and `Recognition model: Not configured|Ready|Unknown`.
- **CameraWorkspace** owns the camera lifecycle through `useCamera`; **CameraPreview**, **CameraControls**, and **CameraStatus** are presentational. Camera state is independent from backend/model state, so the preview works while the backend is offline.
- **CaptionPanel** renders separate Thai (`lang="th"`) and English (`lang="en"`) areas. Without a prediction it shows an explicit “sign recognition is not configured” placeholder; it never fabricates captions.
- **StatusMessage** is the shared notice component; errors use `role="alert"`, other variants `role="status"`.

Available frontend commands:

| Command | Purpose |
|---|---|
| `npm run dev` | Dev server at <http://127.0.0.1:5173> |
| `npm run lint` | ESLint (flat config: TypeScript + React hooks/refresh) |
| `npm run typecheck` | TypeScript (`tsc --noEmit`) |
| `npm test` | Vitest + React Testing Library |
| `npm run test:watch` | Vitest watch mode |
| `npm run build` | Type check + production build |
| `npm run preview` | Preview the production build |

## Running tests and checks

```bash
./scripts/test_all.sh
```

Or individually:

```bash
# Backend (run from backend/ so the `app` package is importable)
cd backend && .venv/bin/python -m pytest

# Frontend lint
cd frontend && npm run lint

# Frontend type check
cd frontend && npm run typecheck

# Frontend unit tests
cd frontend && npm test

# Frontend production build (runs type check first)
cd frontend && npm run build
```

## Continuous integration

`.github/workflows/ci.yml` runs on pushes to `main` and `agent/**` branches and on every pull request:

- **Backend job**: Python 3.11, installs `backend/requirements-dev.txt` (lightweight, no ML stack), runs `python -m pytest`.
- **ML job**: Python 3.11, installs `backend/requirements-dev.txt` + `backend/requirements-ml.txt`, runs the `ml/` Pytest suite (synthetic fixtures).
- **Frontend job**: Node.js 24, `npm ci` from `frontend/package-lock.json`, `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`.

The workflow uses read-only repository permissions and no secrets. Validate it locally with [actionlint](https://github.com/rhysd/actionlint): `actionlint .github/workflows/ci.yml`.

## ML pipeline

The ML work lives in `ml/` and currently runs on **synthetic fixtures only** because dataset licensing is unresolved (see [`DATASET_AUDIT.md`](DATASET_AUDIT.md)).

```bash
# Install the ML dependencies (no PyTorch needed for the baseline)
backend/.venv/bin/python -m pip install -r backend/requirements-ml.txt

# Run the ML tests
cd ml && ../backend/.venv/bin/python -m pytest

# Generate the (synthetic demo) profile and split reports
cd ml
PYTHONPATH=src ../backend/.venv/bin/python -m tsl_ml.cli profile --output reports/dataset_profile.md
PYTHONPATH=src ../backend/.venv/bin/python -m tsl_ml.cli split --seed 42 --output reports/split_report.md

# Train only with a lawful canonical dataset (JSONL); refuses synthetic data by default
PYTHONPATH=src ../backend/.venv/bin/python -m tsl_ml.cli train --dataset path/to/samples.jsonl
```

Canonical format and field semantics: [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md). `ml/data/*` and `ml/artifacts/*` are git-ignored; never commit datasets, recordings, or model weights.

## Model inference

The inference layer is implemented but has no trained model (dataset licensing is unresolved). Configuration lives in `.env`:

```bash
INFERENCE_PROVIDER=none          # none | mock | artifact
# MODEL_ARTIFACT_DIR=ml/artifacts/run
# ML_SRC_PATH=ml/src            # shared feature extraction for real models
```

- Check readiness: `GET http://127.0.0.1:8000/api/model/status`.
- `mock` is for pipeline tests only; its events are flagged `is_mock` and are not recognition.
- Architecture, artifact format, and the prediction protocol: [`INFERENCE_ARCHITECTURE.md`](INFERENCE_ARCHITECTURE.md), [`MODEL_ARTIFACT_FORMAT.md`](MODEL_ARTIFACT_FORMAT.md), [`PREDICTION_PROTOCOL.md`](PREDICTION_PROTOCOL.md).
- Inference tests: `cd backend && .venv/bin/python -m pytest ../tests/backend/test_inference_service.py ../tests/backend/test_ws_prediction.py -v`.

## Caption engine

`sign_prediction` events are mapped to reviewed Thai/English text through a versioned gloss registry (`vocabulary/gloss_registry.json`) using the deterministic pipeline `GlossProcessor → TranslationResolver → CaptionFormatter`. Only `workflow_status=published` entries with recorded TSL linguistic review, Thai/English translation review, approver authorization, definition, provenance and both captions produce single-gloss captions. Phrase mappings (`phrase_mappings[]`) require approved segmentation evidence and remain disabled for production sequence captions by default; multi-gloss sequences never concatenate per-gloss captions into sentence text. Production contains no verified vocabulary or phrase mappings yet. Governance lifecycle and contribution process: [`VOCABULARY_GOVERNANCE.md`](VOCABULARY_GOVERNANCE.md), [`REGISTRY_CONTRIBUTION.md`](REGISTRY_CONTRIBUTION.md), [`SEGMENTATION_SPEC.md`](SEGMENTATION_SPEC.md).

```bash
# Registry readiness (also shows the vocabulary version)
curl -s http://127.0.0.1:8000/api/caption/status

# Caption tests
cd backend && .venv/bin/python -m pytest ../tests/backend/test_caption_service.py ../tests/backend/test_ws_caption.py -v
cd frontend && npx vitest run src/components/CaptionPanel.test.tsx src/transport/captionHistory.test.ts
```

The registry currently has no verified TSL vocabulary, so real captions are not available. Review workflow, statuses, and event schema: [`CAPTION_ENGINE.md`](CAPTION_ENGINE.md).

## Repository layout

```text
backend/            FastAPI app (runtime code in app/, requirements*.txt, pytest.ini)
frontend/           React + TypeScript + Vite app; unit tests colocated in src/
ml/                 ML workspace (data/, notebooks/, src/, training/, artifacts/) — no real data committed
tests/backend/      Pytest suite
tests/integration/  Cross-module integration tests (later steps)
docs/               Setup and architecture documentation
scripts/            setup_macos.sh, test_all.sh
.github/workflows/  CI workflow
```

The `ml/data/*/` and `ml/artifacts/` directories are git-ignored except for `.gitkeep` placeholders. Do not commit raw recordings, private annotations, or model weights.

## Troubleshooting

- **`Python 3.11 is required`**: install Python 3.11 (see above) or pass `PYTHON_BIN=/path/to/python3.11 ./scripts/setup_macos.sh`.
- **`starlette.testclient requires httpx2`**: install dev requirements with `backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt`.
- **Backend fails to start with a validation error**: one of `APP_ENV`, `API_PORT`, `API_HOST`, or `CORS_ORIGINS` in your shell or `.env` is invalid; the error message names the field.
- **Browser blocked by CORS**: add the exact origin (scheme, host, port) to `CORS_ORIGINS`. Wildcards are rejected; restart the backend after editing `.env`.
- **`npm warn install-scripts esbuild`**: recent npm versions restrict postinstall scripts by default. `vite build` still works; if esbuild fails to run, approve it with `npm install-scripts approve esbuild` (or `npm approve-scripts esbuild` depending on your npm version).
- **Camera does not start**: browsers only allow camera access in secure contexts. Use `http://localhost` / `http://127.0.0.1` or HTTPS, and grant camera permission.
- **UI shows “Backend unavailable”**: start the backend (`cd backend && .venv/bin/python -m app`) and check `VITE_API_BASE_URL` in `.env`. The Retry button re-runs the health check. A connected backend with “Recognition model: Not configured” is expected until a model is integrated.
- **ESLint fails after a dependency change**: the config targets ESLint 9 with TypeScript 5.7 and React 19; see `frontend/eslint.config.js`.
- **Port already in use**: stop the other process or change `API_PORT` (and update `VITE_*` URLs in `.env` accordingly).
- **Privacy**: camera frames stay in the browser; the MVP architecture sends only landmark data to the backend.
