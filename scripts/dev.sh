#!/usr/bin/env bash
# Start FastAPI, the LiveKit worker when VOICE_PROVIDER=mazed, and the Terminal.
# Open http://localhost:4317. Ctrl+C stops all of them.
set -euo pipefail
set -m
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

if [[ ! -x "$ROOT/.venv/bin/uvicorn" || ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "Missing .venv. From the repo root: python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt"
  exit 1
fi

voice_provider="text"
if [[ -f "$ROOT/.env" ]]; then
  # One assignment. The rest of the file stays unread here.
  raw="$(grep -E '^[[:space:]]*VOICE_PROVIDER=' "$ROOT/.env" | tail -n 1 || true)"
  if [[ -n "$raw" ]]; then
    raw="${raw#*=}"
    raw="${raw%%#*}"
    raw="${raw//[[:space:]]/}"
    raw="${raw%\"}"
    raw="${raw#\"}"
    raw="${raw%\'}"
    raw="${raw#\'}"
    if [[ -n "$raw" ]]; then
      voice_provider="$raw"
    fi
  fi
fi

pids=()
stopping=0

prefix() {
  local tag="$1"
  local line
  while IFS= read -r line || [[ -n "$line" ]]; do
    printf '[%s] %s\n' "$tag" "$line"
  done
}

kill_tree() {
  local pid="$1"
  local child
  local children
  children="$(pgrep -P "$pid" 2>/dev/null || true)"
  for child in $children; do
    kill_tree "$child"
  done
  kill "$pid" 2>/dev/null || true
}

cleanup() {
  if [[ "$stopping" -eq 1 ]]; then
    return
  fi
  stopping=1
  local pid
  for pid in "${pids[@]+"${pids[@]}"}"; do
    kill_tree "$pid"
  done
}

trap cleanup EXIT
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM

start_logged() {
  local tag="$1"
  shift
  "$@" > >(prefix "$tag") 2>&1 &
  pids+=("$!")
}

export PYTHONUNBUFFERED=1
start_logged api "$ROOT/.venv/bin/uvicorn" backend.app.main:app \
  --host 127.0.0.1 --port 8000 --reload --reload-dir backend

if [[ "$voice_provider" == "mazed" ]]; then
  start_logged agent "$ROOT/.venv/bin/python" -m backend.app.voice.livekit_agent dev
else
  echo "[agent] skipped"
fi

echo "[api] waiting for http://127.0.0.1:8000/health"
api_ready=0
for _ in $(seq 1 90); do
  if curl -sf "http://127.0.0.1:8000/health" >/dev/null; then
    api_ready=1
    break
  fi
  sleep 0.5
done
if [[ "$api_ready" -ne 1 ]]; then
  echo "[api] health check failed"
  exit 1
fi

start_logged web bash -c 'cd "$1" && exec npm run dev -- -H localhost -p 4317' bash "$ROOT/web"

echo "[web] waiting for http://localhost:4317"
web_ready=0
for _ in $(seq 1 120); do
  code="$(curl -s -o /dev/null -w '%{http_code}' "http://localhost:4317/" || true)"
  if [[ "$code" =~ ^[23] ]]; then
    web_ready=1
    break
  fi
  sleep 0.5
done
if [[ "$web_ready" -ne 1 ]]; then
  echo "[web] did not answer on port 4317"
  exit 1
fi

echo "Open http://localhost:4317"
wait
