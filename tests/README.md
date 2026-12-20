# Tests

Keep all test data synthetic: do not commit real participant video, audio, landmarks, or other personal data.

| Location | What lives here | How to run |
|---|---|---|
| `tests/backend/` | Pytest suite for the FastAPI app, schemas, WebSocket endpoint, and inference service | `cd backend && .venv/bin/python -m pytest` |
| `tests/integration/` | Cross-module and frontend/backend integration tests (added in later steps) | documented when added |
| `frontend/src/**/*.test.tsx` | Vitest + React Testing Library unit tests (colocated with source so TypeScript resolves them) | `cd frontend && npm test` |

Run every automated check (backend tests, frontend type check, frontend tests, production build) with:

```bash
./scripts/test_all.sh
```

Notes:
- Backend tests import the app via `pythonpath = .` in `backend/pytest.ini`, so run pytest from `backend/`.
- Camera hardware cannot be exercised in headless tests; camera and landmark code must be tested with mocked `navigator.mediaDevices` / MediaPipe modules, plus the manual device checklist in the docs.
