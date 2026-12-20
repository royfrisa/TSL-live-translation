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

echo "==> [1/4] Backend tests (pytest)"
(cd backend && .venv/bin/python -m pytest)

echo "==> [2/4] Frontend type check (tsc)"
(cd frontend && npm run typecheck)

echo "==> [3/4] Frontend unit tests (vitest)"
(cd frontend && npm test)

echo "==> [4/4] Frontend production build (vite build)"
(cd frontend && npm run build)

echo "All checks passed."
