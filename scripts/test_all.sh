#!/usr/bin/env bash
# Runs every automated check required before a commit or push.
# Prerequisite: ./scripts/setup_macos.sh has been run at least once.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -x backend/.venv/bin/python ]]; then
  echo "backend/.venv is missing. Run ./scripts/setup_macos.sh first." >&2
  exit 1
fi
if [[ ! -d frontend/node_modules ]]; then
  echo "frontend/node_modules is missing. Run ./scripts/setup_macos.sh first." >&2
  exit 1
fi

echo "==> [1/6] Backend tests (pytest)"
(cd backend && .venv/bin/python -m pytest)

echo "==> [2/6] Frontend lint (eslint)"
(cd frontend && npm run lint)

echo "==> [3/6] Frontend type check (tsc)"
(cd frontend && npm run typecheck)

echo "==> [4/6] Frontend unit tests (vitest)"
(cd frontend && npm test)

echo "==> [5/6] Frontend production build (vite build)"
(cd frontend && npm run build)

echo "==> [6/6] ML pipeline tests (pytest, synthetic fixtures)"
if (cd backend && .venv/bin/python -c "import numpy, pandas, sklearn, yaml" >/dev/null 2>&1); then
  (cd ml && ../backend/.venv/bin/python -m pytest)
else
  echo "SKIPPED: install backend/requirements-ml.txt to run the ML tests."
  echo "         (CI runs them in the dedicated ML job.)"
fi

echo "All checks passed."
