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

- A React + TypeScript + Vite frontend with a browser camera preview.
- A FastAPI backend with a health endpoint and a placeholder WebSocket endpoint that validates landmark packets and returns `model_not_configured`.
- A modular inference interface awaiting a trained, validated model.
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
frontend/           React + TypeScript + Vite app (unit tests colocated in src/)
ml/                 ML workspace: data/, notebooks/, src/, training/, artifacts/ (empty placeholders; ignored)
tests/backend/      Pytest suite
tests/integration/  Cross-module integration tests (added in later steps)
docs/               Documentation (start with docs/SETUP.md)
scripts/            setup_macos.sh, test_all.sh
.env.example        Environment variable template (copy to .env)
```

## Requirements

- Python **3.11.x**
- Node.js **20+** and npm
- Git
- A modern browser with camera support

## Quick start

```bash
chmod +x scripts/setup_macos.sh scripts/test_all.sh
./scripts/setup_macos.sh
```

Then start the backend and frontend in two terminals:

```bash
# Terminal 1 — backend
cd backend && .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2 — frontend
cd frontend && npm run dev
```

Open <http://127.0.0.1:5173>. Health check: <http://127.0.0.1:8000/api/health>. API docs: <http://127.0.0.1:8000/docs>.

The setup script locates Python 3.11 (`PYTHON_BIN`, `python3.11`, or `uv`), creates `backend/.venv`, installs backend runtime + dev dependencies, copies `.env.example` to `.env` when missing, and runs `npm install` in `frontend/`.

For manual setup, environment variables, and troubleshooting, see [`docs/SETUP.md`](docs/SETUP.md).

## Testing

```bash
./scripts/test_all.sh
```

| Check | Command |
|---|---|
| Backend tests (Pytest) | `cd backend && .venv/bin/python -m pytest` |
| Frontend type check | `cd frontend && npm run typecheck` |
| Frontend unit tests (Vitest + Testing Library) | `cd frontend && npm test` |
| Frontend production build | `cd frontend && npm run build` |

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
