# MediaPipe Landmark Extraction

Browser-side computer-vision extraction for the TSL Live Translation MVP. This step turns live camera frames into structured hand, pose, and face landmarks. It is **landmark extraction, not sign recognition or translation**.

## Scope

- Runs entirely in the browser on the existing `<video>` element from the camera subsystem.
- No video frames, landmarks, or recordings are sent to the Python backend in this step.
- No TSL classification, gloss prediction, translation, or model inference is implemented.

## Architecture

```text
Camera MediaStream -> <video> (Step 4 camera hook)
        |
        v
useLandmarks (mediapipe/useLandmarks.ts)
  - initializes Hand/Pose/Face landmarkers independently
  - throttled, non-overlapping frame loop (requestVideoFrameCallback or rAF)
        |
        +--> landmarkerAdapter.detectLandmarks (synchronous per-model inference)
        |
        v
convertResults.buildLandmarkFrame -> LandmarkFrame (tsl-landmarks-1)
        |
        +--> subscribe() -> LandmarkOverlay -> canvas drawing (overlayDrawing.ts)
        +--> throttled React state -> LandmarkStatus / DebugPanel
```

File map (`frontend/src/mediapipe/`):

| File | Responsibility |
|---|---|
| `types.ts` | Versioned internal data model (`LANDMARK_SCHEMA_VERSION = "tsl-landmarks-1"`) |
| `mediapipeConfig.ts` | Pinned model URLs, env overrides, FPS cap, max hands |
| `mediapipeLandmarkers.ts` | Real MediaPipe factories + WASM fileset (bundled via Vite `?url`) |
| `landmarkerAdapter.ts` | Injectable-factory orchestration: init per model, detect, close |
| `convertResults.ts` | Pure result -> internal model conversion and validation |
| `frameScheduler.ts` | `requestVideoFrameCallback`/rAF source and the pure frame-decision function |
| `useLandmarks.ts` | Lifecycle hook: init, loop, throttling, stats, cleanup |
| `overlayDrawing.ts` | Cover-transform mapping and canvas rendering |

## Task configuration

| Task | Options |
|---|---|
| Hand | `runningMode: "VIDEO"`, `numHands: 2`, confidence thresholds 0.5 |
| Pose | `runningMode: "VIDEO"`, `numPoses: 1`, no segmentation masks, thresholds 0.5 |
| Face | `runningMode: "VIDEO"`, `numFaces: 1`, blendshapes on, transformation matrix on, thresholds 0.5 |
| Delegate | CPU (broadest compatibility; GPU can be evaluated later) |

Face is **off by default** and toggled in the UI. Toggling it re-initializes the landmarker set (all tasks are closed and recreated) so handles are never shared across configurations.

## Data model

`LandmarkFrame` (`types.ts`) contains:

- `schemaVersion`, `frameId`, `timestampMs`, `video { width, height }`
- `hands[]`: `handedness { label, score }`, normalized `landmarks[]`, metric `worldLandmarks[] | null`
- `pose | null`: normalized `landmarks[]`, metric `worldLandmarks[] | null`
- `face | null`: normalized `landmarks[]`, `blendshapes[]`, `transformationMatrix | null`
- `detection { handCount, poseDetected, faceDetected }`, `latencyMs`, `activeModels[]`

Rules:

- Normalized and world coordinates are separate fields and never merged.
- `visibility`/`presence` are `null` when the model does not supply them (never invented).
- Handedness is copied from the model; it is not inferred or swapped for the mirrored preview.
- A hand/pose/face with an incomplete or non-finite landmark array is dropped entirely (indices are never shifted).

Schema changes must bump `LANDMARK_SCHEMA_VERSION`. This is an internal model, **not** the final backend/ML contract; the canonical feature schema is reviewed before Step 6.

## Frame processing

- Only runs while the camera is active (`enabled`).
- Uses `requestVideoFrameCallback` when available (per decoded frame + `mediaTime`), else `requestAnimationFrame` with `currentTime`.
- Skips duplicate frames, throttles to `DEFAULT_MAX_FPS = 15` (configurable), and guards against overlapping inference.
- Timestamps are strictly increasing, as MediaPipe requires.
- Inference is synchronous on the main thread. A Web Worker is intentionally not introduced before measuring.
- React state is updated at most every 200 ms with a summary and statistics; full frames go to overlay listeners and the latest-frame ref only.

## Performance measurement

The debug panel (“Developer debug”) and `LandmarkStats` record measured values only:

- Model initialization time per task
- Rolling average inference latency
- Processing FPS
- Detection rates for hands/pose/face
- Browser user agent and platform

No benchmark numbers are claimed until someone measures them on real hardware.

## Model assets

Official pinned URLs (versioned path `…/float16/1/…`):

| Model | URL | Size (HEAD) |
|---|---|---|
| Hand | `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task` | ~7.8 MB |
| Pose (lite) | `https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task` | ~5.8 MB |
| Face | `https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task` | ~3.8 MB |

The WASM runtime is **not** loaded from a CDN: `vision_wasm_internal.js/.wasm` are imported from the installed `@mediapipe/tasks-vision` package with Vite `?url`, so the runtime is locked to the lockfile version.

### Local vs remote hosting

| Aspect | Official remote URLs (default) | Local hosting (`scripts/download_mediapipe_models.sh`) |
|---|---|---|
| Availability | Depends on Google storage/CDN and network | Works offline after download |
| Loading speed | Cached by browser; may be slower first load | Served with the app, usually faster |
| Security/privacy | Third-party origin contacted at runtime | No third-party request |
| Deployment complexity | None | Model files must be provisioned (not committed) |
| Licensing | Subject to Google/MediaPipe model terms | Same terms; redistribution must be verified |

Local copies are git-ignored. Set `VITE_MEDIAPIPE_MODEL_BASE_URL=/models` (or per-model `VITE_MEDIAPIPE_*_MODEL_URL`) after downloading.

## Licensing and attribution

- `@mediapipe/tasks-vision` is distributed under Apache-2.0 (`node_modules/@mediapipe/tasks-vision/LICENSE`), with a NOTICE file that must be preserved.
- Model asset licenses/terms must be confirmed from the official model cards before any redistribution. This repository does not commit model files, and no commercial use of third-party model assets is assumed.
- MediaPipe's privacy notice states that input data is processed on device but performance/utilization metrics may be sent to Google. This app does not send camera data to its own backend in this step.

## Browser support

| Browser | Status |
|---|---|
| Desktop Chrome/Edge | Expected (WASM + CPU) |
| Desktop Safari | Expected; verify WASM/performance |
| iPad/iPhone Safari | Expected; face + pose may be slow on older devices |
| Android Chrome | Expected |

Automated tests use mocked adapters and prove **none** of the above. Real-device results are recorded only after manual testing (see [`MEDIAPIPE_MANUAL_TESTING.md`](MEDIAPIPE_MANUAL_TESTING.md)).

## Testing

- Unit tests mock the MediaPipe adapter/factories: initialization, partial failure, detection isolation, conversion, coordinate preservation, handedness, timestamps, frame decisions, overlay transform, subscription lifecycle, and cleanup.
- Mocked tests do not prove model accuracy or device compatibility.

## Known limitations

- Synchronous inference can block the main thread on low-powered devices; measure before optimizing.
- No GPU delegate yet.
- Face re-enable reloads all models (rare action, simple correctness).
- Handedness is reported from the model's perspective; the preview is mirrored visually only.
- The rear-camera preview remains mirrored (inherited from the Step 4 CSS), so overlay and video stay aligned but the image is not mirrored-corrected.
- No landmark smoothing across frames yet.
