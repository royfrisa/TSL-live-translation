#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

command -v node >/dev/null 2>&1 || { echo "Node.js 20+ is required. Install it and retry."; exit 1; }
command -v npm >/dev/null 2>&1 || { echo "npm is required. Install Node.js 20+ and retry."; exit 1; }

PYTHON_BIN="${PYTHON_BIN:-$(command -v python3.11 || command -v python3 || true)}"
if [[ -z "$PYTHON_BIN" ]]; then
  echo "Python 3.11 is required. Install it and retry."
  exit 1
fi

PY_VERSION="$("$PYTHON_BIN" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
if [[ "$PY_VERSION" != "3.11" ]]; then
  echo "This setup is pinned to Python 3.11.x; detected Python $PY_VERSION at $PYTHON_BIN."
  echo "Install Python 3.11, then retry. With Homebrew, try:"
  echo '  brew install python@3.11'
  echo '  export PATH="$(brew --prefix python@3.11)/bin:$PATH"'
  exit 1
fi

if [[ ! -d backend/.venv ]]; then
  "$PYTHON_BIN" -m venv backend/.venv
fi
source backend/.venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt

echo "Installing frontend dependencies..."
(cd frontend && npm install)

echo "\nSetup complete. Start backend and frontend in separate Terminal windows."
echo "Backend: source backend/.venv/bin/activate && cd backend && uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
echo "Frontend: cd frontend && npm run dev"
