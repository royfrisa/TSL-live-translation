# Thai Sign Language to Bilingual Live Captions

**MVP starter repository | Version 0.1.0 | 20 December 2026**

A browser-first project to explore real-time Thai Sign Language (TSL) recognition and display reviewed Thai and English captions.

> **Current status:** this repository is a development scaffold, not a trained TSL translator. It includes a camera-preview frontend, a FastAPI health endpoint, a placeholder WebSocket inference endpoint, development setup instructions, and project documentation. The TSL recognition model, dataset pipeline, and production translation layer still need to be developed and validated.

## MVP boundary

**In scope**
- Camera capture from a browser on a laptop, tablet, or phone, subject to browser/device permission and compatibility.
- Browser-side visual landmark extraction using MediaPipe Tasks Vision.
- A Python inference service with a stable JSON/WebSocket contract.
- Baseline recognition of a small, reviewed set of isolated signs.
- Separate Thai and English caption fields, including an uncertain/unknown state.
- Signer-independent evaluation and privacy-conscious data handling.

**Out of scope for this MVP**
- General continuous TSL-to-sentence translation.
- ESP32, camera modules, smart glasses, wearable hardware, and audio output.
- Production claims about accuracy, latency, or accessibility before evaluation.

## Recommended architecture

1. The browser requests camera permission through `getUserMedia()` and displays a preview.
2. MediaPipe Tasks Vision extracts hand landmarks; pose and face features are added after the first camera/hand pipeline is stable.
3. The browser buffers timestamped feature sequences and sends landmark data (not raw video by default) to the backend through WebSocket.
4. FastAPI validates the payload and calls the model-inference service.
5. The prediction returns a gloss ID, confidence, and status.
6. A reviewed caption dictionary maps the gloss ID to Thai and English display text.
7. The UI displays the result or an explicit “not recognized / uncertain” state.

See [`docs/PROJECT_DOCUMENTATION.md`](docs/PROJECT_DOCUMENTATION.md), [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), and [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md).

## Team ownership

| Role | Owner | Main responsibility |
|---|---|---|
| ML / Data | Developer 1 | Dataset audit, annotation, preprocessing, baseline model, evaluation |
| CV / Inference | Developer 2 | Browser camera, MediaPipe, landmark sequence, FastAPI/WebSocket integration |
| Product / Integration | Project lead | Scope, UX, API contracts, coordination, testing with TSL users, release decisions |

Detailed responsibilities: [`docs/TEAM_AND_MILESTONES.md`](docs/TEAM_AND_MILESTONES.md).

## Requirements

- macOS 13+ recommended for this setup guide (other operating systems can be supported with equivalent tools).
- Python 3.11.x.
- Node.js 20 or newer and npm.
- Git.
- A modern browser with camera permission support.
- Internet access for the initial dependency install and MediaPipe model assets if those are hosted remotely.

Check versions:

```bash
python3 --version
node --version
npm --version
git --version
```

## Quick start on macOS

1. Download or clone this repository.
2. Open Terminal and move into the repository folder.
3. Run the setup script:

```bash
chmod +x scripts/setup_macos.sh
./scripts/setup_macos.sh
```

4. Start the backend in Terminal window 1:

```bash
source backend/.venv/bin/activate
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

5. Start the frontend in Terminal window 2:

```bash
cd frontend
npm run dev
```

6. Open the URL printed by Vite (normally `http://localhost:5173`). Click **Start camera** and allow access. The camera preview is local to the browser in this scaffold.
7. Check the backend at `http://127.0.0.1:8000/api/health` and API docs at `http://127.0.0.1:8000/docs`.

For complete instructions and troubleshooting, see [`docs/SETUP_GUIDE_MACOS.md`](docs/SETUP_GUIDE_MACOS.md). That guide also explains how to publish the folder to a new GitHub repository.

## Important current limitations

- The current UI captures and previews camera video only. MediaPipe landmark extraction is the next implementation task.
- The WebSocket endpoint validates the shape of a landmark packet and returns `model_not_configured`; it does not recognize signs yet.
- The caption dictionary contains no real vocabulary by default. Add only glosses and translations reviewed by a competent TSL signer/interpreter.
- The project does not include any third-party TSL training videos or model weights.
- Dataset access, license terms, signer consent, and research/commercial permissions must be checked before use.

## Development rules

- Agree on the landmark feature schema before training and inference work diverge.
- Split training, validation, and test data by signer wherever possible.
- Do not commit raw videos, identifiable recordings, private labels, credentials, or large model files.
- Never treat a model confidence score as proof of linguistic correctness.
- Include TSL signers/Deaf-community reviewers in vocabulary, caption, and usability decisions.

## Useful links

- [TSL-ONE dataset](https://tsl-one.github.io/)
- [NECTEC Thai Sign Language annotation dataset](https://opend-portal.nectec.or.th/en/dataset/tsl)
- [MediaPipe Tasks Vision](https://developers.google.com/edge/mediapipe/solutions/vision/overview)
- [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/)
- [React](https://react.dev/)
- [Vite](https://vite.dev/)
- [PyTorch](https://pytorch.org/)
