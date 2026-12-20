#!/usr/bin/env bash
# Downloads the official MediaPipe model assets for local/offline hosting.
#
# The models are NOT committed to Git (see .gitignore) and remain subject to
# their own license terms. The app uses the official remote URLs by default;
# run this only if you want local copies (offline development, faster reloads).
#
# Usage:
#   ./scripts/download_mediapipe_models.sh
#   # then set VITE_MEDIAPIPE_MODEL_BASE_URL=/models in .env
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST_DIR="${ROOT_DIR}/frontend/public/models"

HAND_URL="https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
POSE_URL="https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
FACE_URL="https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"

command -v curl >/dev/null 2>&1 || { echo "curl is required." >&2; exit 1; }
mkdir -p "$DEST_DIR"

fetch() {
  local url="$1" output="$2"
  if [[ -f "$output" ]]; then
    echo "already present: $output"
    return
  fi
  echo "downloading: $url"
  curl -fL --retry 3 --proto '=https' -o "$output" "$url"
}

fetch "$HAND_URL" "$DEST_DIR/hand_landmarker.task"
fetch "$POSE_URL" "$DEST_DIR/pose_landmarker_lite.task"
fetch "$FACE_URL" "$DEST_DIR/face_landmarker.task"

printf '\nModels saved in %s (git-ignored).\n' "$DEST_DIR"
printf 'To use them, set VITE_MEDIAPIPE_MODEL_BASE_URL=/models in .env and restart the dev server.\n'
