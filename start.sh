#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ ! -d "$ROOT_DIR/frontend/dist" ]; then
  echo "Building Ray Compiler frontend..."
  npm --prefix "$ROOT_DIR/frontend" run build
fi

HOST="${RAY_HOST:-0.0.0.0}"
PORT="${RAY_PORT:-8000}"

echo "Starting Ray Compiler at http://127.0.0.1:${PORT} (listening on ${HOST}:${PORT} for multi-device access)"
exec "$ROOT_DIR/backend/.venv/bin/uvicorn" app.main:app \
  --app-dir "$ROOT_DIR/backend" \
  --host "$HOST" \
  --port "$PORT" \
  --timeout-keep-alive 75
