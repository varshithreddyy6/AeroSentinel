#!/usr/bin/env bash
#
# AeroSentinel — one-command launcher.
# Starts the FastAPI backend and the Vite frontend, killing any stale
# processes that might be holding the same ports (a common cause of
# "address already in use" on restart).
#
# Usage:
#   ./start.sh            # start backend + frontend
#   ./start.sh backend    # start only the backend
#   ./start.sh frontend   # start only the frontend
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"

# --- Kill stale processes on our ports (idempotent restart) ----------------
kill_port() {
  local port="$1"
  local pids
  pids=$( (ss -ltnp 2>/dev/null || netstat -ltnp 2>/dev/null) | grep ":${port} " | grep -oP 'pid=\K[0-9]+' | sort -u ) || true
  if [ -n "$pids" ]; then
    echo ">> Freeing port ${port} (killing: $(echo "$pids" | tr '\n' ' '))"
    kill -9 $pids 2>/dev/null || true
    sleep 1
  fi
}

kill_port "$BACKEND_PORT"
kill_port "$FRONTEND_PORT"

start_backend() {
  echo ">> Starting backend on http://0.0.0.0:${BACKEND_PORT} ..."
  cd "$ROOT/backend"
  python3 -m uvicorn app.main:app --host 0.0.0.0 --port "$BACKEND_PORT"
}

start_frontend() {
  echo ">> Starting frontend on http://0.0.0.0:${FRONTEND_PORT} ..."
  cd "$ROOT/frontend"
  npm run dev -- --host 0.0.0.0 --port "$FRONTEND_PORT"
}

TARGET="${1:-all}"
case "$TARGET" in
  backend)
    start_backend
    ;;
  frontend)
    start_frontend
    ;;
  all)
    start_backend &
    BACKEND_PID=$!
    sleep 3
    start_frontend
    ;;
  *)
    echo "Usage: $0 [backend|frontend|all]"
    exit 1
    ;;
esac
