#!/usr/bin/env bash
# Start Capco Agentic Document Processing — FastAPI (uv) + Next.js
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

API_PORT="${API_PORT:-8000}"
WEB_PORT="${WEB_PORT:-3000}"

RED='\033[0;31m'
NAVY='\033[0;34m'
NC='\033[0m'

info() { printf "${NAVY}==>${NC} %s\n" "$*"; }
err() { printf "${RED}error:${NC} %s\n" "$*" >&2; }

if ! command -v uv >/dev/null 2>&1; then
  err "uv is required. Install: https://docs.astral.sh/uv/getting-started/installation/"
  exit 1
fi

if ! command -v npm >/dev/null 2>&1; then
  err "npm is required to run the Next.js UI."
  exit 1
fi

if [[ ! -f "$ROOT/.env" ]]; then
  err "Missing .env — copy .env.example and set VISION_AGENT_API_KEY / OPENAI_API_KEY"
  exit 1
fi

info "Syncing Python dependencies with uv…"
UV_LINK_MODE="${UV_LINK_MODE:-copy}" uv sync

info "Installing web dependencies…"
(
  cd "$ROOT/web"
  if [[ ! -d node_modules ]]; then
    npm install
  fi
)

API_PID=""
WEB_PID=""

cleanup() {
  info "Shutting down…"
  if [[ -n "$WEB_PID" ]] && kill -0 "$WEB_PID" 2>/dev/null; then
    kill "$WEB_PID" 2>/dev/null || true
  fi
  if [[ -n "$API_PID" ]] && kill -0 "$API_PID" 2>/dev/null; then
    kill "$API_PID" 2>/dev/null || true
  fi
  wait 2>/dev/null || true
}

trap cleanup EXIT INT TERM

info "Starting FastAPI on http://localhost:${API_PORT}"
(
  cd "$ROOT"
  export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
  UV_LINK_MODE="${UV_LINK_MODE:-copy}" uv run uvicorn src.api.main:app --reload --host 127.0.0.1 --port "$API_PORT"
) &
API_PID=$!

info "Starting Next.js on http://localhost:${WEB_PORT}"
(
  cd "$ROOT/web"
  export NEXT_PUBLIC_API_URL="${NEXT_PUBLIC_API_URL:-http://localhost:${API_PORT}}"
  npm run dev -- --port "$WEB_PORT"
) &
WEB_PID=$!

printf "\n"
info "Capco Agentic Document Processing"
info "  UI:  http://localhost:${WEB_PORT}"
info "  API: http://localhost:${API_PORT}/api/health"
info "Press Ctrl+C to stop both services."
printf "\n"

wait
