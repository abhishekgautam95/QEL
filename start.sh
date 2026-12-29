#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$ROOT_DIR/.venv/bin/uvicorn"

if [ ! -x "$PY" ]; then
  PY="uvicorn"
fi

if [ ! -d "$ROOT_DIR/web/dist" ]; then
  echo "Building web frontend (web/dist)..."
  (cd "$ROOT_DIR/web" && npm run build)
fi

echo "Starting QEL Lab on http://127.0.0.1:8000 (API docs: /docs)"
exec "$PY" app.main:app --app-dir "$ROOT_DIR/server" --host "${QEL_HOST:-0.0.0.0}" --port "${QEL_PORT:-8000}"
