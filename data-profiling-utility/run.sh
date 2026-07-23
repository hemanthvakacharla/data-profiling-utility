#!/usr/bin/env bash
# One-command launcher: builds the UI and serves the whole Data Profiling Utility
# (API + built React app) as a SINGLE process on http://localhost:8000.
# No separate dev server, no proxy, no second terminal.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
PORT="${PORT:-8000}"
ENGINE="$ROOT/../standalone-phi-pii-profiler"

echo "==> [1/3] Backend deps"
cd "$ROOT/api"
[ -d .venv ] || python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install -q --upgrade pip
pip install -q -r requirements-dev.txt
pip install -q -e "$ENGINE"

echo "==> [2/3] Building the frontend (this can take a minute the first time)"
cd "$ROOT/web"
[ -d node_modules ] || npm install
npm run build
if [ ! -f "$ROOT/web/dist/index.html" ]; then
  echo "ERROR: frontend build did not produce web/dist/index.html" >&2
  exit 1
fi

echo "==> [3/3] Starting the Data Profiling Utility"
# free the port so a stale server can't answer with old code
if command -v lsof >/dev/null 2>&1; then
  lsof -ti:"${PORT}" | xargs kill -9 2>/dev/null || true
fi
cd "$ROOT/api"
export DPU_ENVIRONMENT="${DPU_ENVIRONMENT:-dev}"
export DPU_DEV_AUTH_ENABLED="${DPU_DEV_AUTH_ENABLED:-true}"
echo ""
echo "    Open  ->  http://localhost:${PORT}"
echo "    Sign in with the 'Developer sign-in' button (no Entra tenant needed in dev)."
echo "    Press Ctrl+C to stop."
echo ""
exec uvicorn dpu.app:create_app --factory --host 0.0.0.0 --port "${PORT}"
