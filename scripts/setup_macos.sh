#!/usr/bin/env bash
# One-command local development setup for macOS (and Linux with equivalent tools).
# Creates backend/.venv (Python 3.11), installs lightweight backend + dev
# dependencies (no PyTorch/OpenCV by default), installs frontend dependencies,
# and creates a local .env from .env.example if one does not exist.
#
# Usage:
#   ./scripts/setup_macos.sh            # core backend + frontend
#   ./scripts/setup_macos.sh --with-ml  # also install optional ML dependencies
set -euo pipefail

WITH_ML=0
for arg in "$@"; do
  case "$arg" in
    --with-ml) WITH_ML=1 ;;
    -h|--help)
      sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Unknown option: $arg (supported: --with-ml, --help)" >&2
      exit 1
      ;;
  esac
done

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

# --- Node.js 20+ -----------------------------------------------------------------
if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "Node.js 20+ and npm are required. Install them and retry." >&2
  exit 1
fi
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
if (( NODE_MAJOR < 20 )); then
  echo "Node.js 20+ is required (detected $(node --version))." >&2
  exit 1
fi

# --- Python 3.11 -----------------------------------------------------------------
# Preference order: explicit PYTHON_BIN, python3.11 on PATH, then `uv` (if installed).
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3.11 || true)}"
if [[ -z "$PYTHON_BIN" ]] && command -v uv >/dev/null 2>&1; then
  echo "Python 3.11 not found on PATH; asking uv to provide it..."
  uv python install 3.11
  PYTHON_BIN="$(uv python find 3.11)"
fi
if [[ -z "$PYTHON_BIN" ]]; then
  echo "Python 3.11 is required but was not found." >&2
  echo "Options:" >&2
  echo "  - Homebrew: brew install python@3.11 && export PATH=\"\$(brew --prefix python@3.11)/bin:\$PATH\"" >&2
  echo "  - uv:       curl -LsSf https://astral.sh/uv/install.sh | sh  (then rerun this script)" >&2
  echo "  - Or rerun with PYTHON_BIN=/path/to/python3.11 ./scripts/setup_macos.sh" >&2
  exit 1
fi
PY_VERSION="$("$PYTHON_BIN" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
if [[ "$PY_VERSION" != "3.11" ]]; then
  echo "This setup is pinned to Python 3.11.x; detected Python $PY_VERSION at $PYTHON_BIN." >&2
  exit 1
fi

if [[ ! -d backend/.venv ]]; then
  "$PYTHON_BIN" -m venv backend/.venv
fi
# shellcheck disable=SC1091
source backend/.venv/bin/activate
python -m pip install --upgrade pip
# Core backend + test dependencies only (fast, no ML stack).
python -m pip install -r backend/requirements-dev.txt

if [[ "$WITH_ML" == "1" ]]; then
  echo "Installing optional ML dependencies (numpy, pandas, scikit-learn, opencv-python, torch)..."
  python -m pip install -r backend/requirements-ml.txt
fi

# --- Local environment file ------------------------------------------------------
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env from .env.example (edit it if your ports or URLs differ)."
fi

# --- Frontend --------------------------------------------------------------------
echo "Installing frontend dependencies..."
(cd frontend && npm install)

printf '\nSetup complete. Start the backend and frontend in two separate terminals:\n'
printf '  Backend:  cd backend && .venv/bin/python -m app\n'
printf '  Frontend: cd frontend && npm run dev\n'
printf 'Then open http://127.0.0.1:5173\n'
printf 'Optional ML stack (Developer 1): backend/.venv/bin/python -m pip install -r backend/requirements-ml.txt\n'
