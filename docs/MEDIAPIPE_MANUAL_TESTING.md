# MediaPipe Manual Testing Checklist

Automated tests use mocked MediaPipe adapters. They verify lifecycle, conversion, and error handling logic only. **Real model behaviour, accuracy, and device performance must be tested manually.**

> **Verification status: no device has been tested yet.** Do not mark a row as passed without an actual test.

Record the browser version, OS version, and device model for every run.

## Device matrix

| # | Device | Browser | Result | Tester | Date | Notes |
|---|---|---|---|---|---|---|
| 1 | Mac laptop/desktop | Chrome | not tested | | | |
| 2 | Mac laptop/desktop | Safari | not tested | | | |
| 3 | iPad | Safari | not tested | | | |
| 4 | iPhone | Safari | not tested | | | |
| 5 | Android phone | Chrome | not tested | | | |

## Test cases (run per device where applicable)

1. **Hand detection, normal lighting** — one hand clearly visible; overlay follows the hand; “Hands: 1”.
2. **Hand detection, lower lighting** — detection may degrade; record the observed rate from the debug panel, not an expectation.
3. **Both hands visible** — “Hands: 2”; left/right colours consistent with reported handedness (remember the preview is mirrored).
4. **Hands partially outside the frame** — no crash; detected points stay aligned with the visible parts.
5. **Different signer distances** (near/far) — overlay alignment holds; record whether detection drops.
6. **Pose detection, upper-body framing** — shoulders/elbows/wrists overlay aligns; “Pose: Detected”.
7. **Face detection** (enable “Face landmarks”) — sparse face dots align; blendshapes appear in the copied frame JSON.
8. **Camera switching** (two cameras) — switching restarts extraction on the new stream without stale overlays.
9. **Model loading failure** (e.g. block the model host or go offline) — a clear “Failed” badge appears; the camera preview keeps working; hand failure does not block pose/face.
10. **Performance with all tasks enabled** (hand + pose + face) — record FPS and average latency from the debug panel; compare with hand-only.

## Recorded measurements

| Device | Browser | Hand-only FPS / latency | All tasks FPS / latency | Notes |
|---|---|---|---|---|
| | | | | |

Measurements are filled in only after real runs.
