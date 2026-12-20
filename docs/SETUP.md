# Development Setup

This guide sets up the TSL Live Translation MVP for local development.

## Requirements

- Python 3.11.x (backend, ML)
- Node.js 20 or newer and npm (frontend)
- Git
- A modern browser with camera support (Chrome, Edge, Safari, Firefox)
- macOS 13+ for the automated setup script; Linux and Windows can follow the manual steps

## One-command setup (macOS / Linux)

```bash
chmod +x scripts/setup_macos.sh scripts/test_all.sh
./scripts/setup_macos.sh
```

The script:

1. Checks Node.js >= 20.
2. Finds Python 3.11 (`PYTHON_BIN`, then `python3.11`, then `uv python install 3.11` if `uv` is available).
3. Creates `backend/.venv` and installs `backend/requirements-dev.txt` (runtime + test dependencies).
4. Copies `.env.example` to `.env` if `.env` does not exist.
5. Runs `npm install` in `frontend/`.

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
python -m pip install -r backend/requirements-dev.txt
```

`backend/requirements.txt` contains runtime dependencies only. `backend/requirements-dev.txt` adds `pytest` and `httpx2` (required by Starlette's `TestClient`).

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
| `APP_ENV` | Backend | `development` | Runtime environment name |

Vite is configured with `envDir: ".."`, so it reads `VITE_*` values from the repository-root `.env` file. Never commit `.env`; only `.env.example` is tracked.

## Running the app

Terminal 1 — backend:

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

## Running tests and checks

```bash
./scripts/test_all.sh
```

Or individually:

```bash
# Backend (run from backend/ so the `app` package is importable)
cd backend && .venv/bin/python -m pytest

# Frontend type check
cd frontend && npm run typecheck

# Frontend unit tests
cd frontend && npm test

# Frontend production build (runs type check first)
cd frontend && npm run build
```

## Repository layout

```text
backend/            FastAPI app (runtime code in app/, requirements, pytest.ini)
frontend/           React + TypeScript + Vite app; unit tests colocated in src/
ml/                 ML workspace (data/, notebooks/, src/, training/, artifacts/) — no real data committed
tests/backend/      Pytest suite
tests/integration/  Cross-module integration tests (later steps)
docs/               Setup and architecture documentation
scripts/            Setup and test helper scripts
```

The `ml/data/*/` and `ml/artifacts/` directories are git-ignored except for `.gitkeep` placeholders. Do not commit raw recordings, private annotations, or model weights.

## Troubleshooting

- **`Python 3.11 is required`**: install Python 3.11 (see above) or pass `PYTHON_BIN=/path/to/python3.11 ./scripts/setup_macos.sh`.
- **`starlette.testclient requires httpx2`**: install dev requirements with `backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt`.
- **`npm warn install-scripts esbuild`**: recent npm versions restrict postinstall scripts by default. `vite build` still works; if esbuild fails to run, approve it with `npm install-scripts approve esbuild` (or `npm approve-scripts esbuild` depending on your npm version).
- **Camera does not start**: browsers only allow camera access in secure contexts. Use `http://localhost` / `http://127.0.0.1` or HTTPS, and grant camera permission.
- **Port already in use**: stop the other process or change `--port` for uvicorn (and update `.env` URLs accordingly).
- **Privacy**: camera frames stay in the browser; the MVP architecture sends only landmark data to the backend.
