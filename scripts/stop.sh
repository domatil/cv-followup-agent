#!/usr/bin/env bash
# Stop this repo's dev processes: listeners on 8000 and 4317, plus the LiveKit worker.
# Other programs on those ports are left running.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

belongs() {
  local pid="$1"
  local cmd cwd
  cmd="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  cwd="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | awk '/^n/ {print substr($0,2); exit}')"
  [[ "$cwd" == "$ROOT"* || "$cmd" == *"$ROOT"* ]]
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

launcher() {
  local cmd="$1"
  [[ "$cmd" == *uvicorn* || "$cmd" == *npm* || "$cmd" == *"next dev"* || "$cmd" == *"next start"* || "$cmd" == *"next-server"* || "$cmd" == *livekit_agent* || "$cmd" == *multiprocessing* ]]
}

stop_pid() {
  local pid="$1"
  local parent grand pcmd gcmd
  parent="$(ps -o ppid= -p "$pid" 2>/dev/null | tr -d ' ' || true)"
  kill_tree "$pid"
  # The listener is already this repo. Also stop its launcher (npm, the reloader)
  # even when that launcher's cwd cannot be read.
  if [[ -n "${parent:-}" && "$parent" != "1" ]]; then
    pcmd="$(ps -p "$parent" -o command= 2>/dev/null || true)"
    if launcher "$pcmd"; then
      grand="$(ps -o ppid= -p "$parent" 2>/dev/null | tr -d ' ' || true)"
      kill_tree "$parent"
      if [[ -n "${grand:-}" && "$grand" != "1" ]]; then
        gcmd="$(ps -p "$grand" -o command= 2>/dev/null || true)"
        if launcher "$gcmd"; then
          kill_tree "$grand"
        fi
      fi
    fi
  fi
}

stop_port() {
  local port="$1"
  local pid
  local pids
  pids="$(lsof -nP -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null || true)"
  for pid in $pids; do
    if belongs "$pid"; then
      echo "stopping pid $pid on port $port"
      stop_pid "$pid"
    fi
  done
}

stop_port 8000
stop_port 4317

# The LiveKit worker dials out and does not listen on 8000 or 4317.
while read -r pid; do
  [[ -z "${pid:-}" ]] && continue
  cmd="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  if [[ "$cmd" == *pgrep* || "$cmd" == *stop.sh* ]]; then
    continue
  fi
  if [[ "$cmd" == *python* && "$cmd" == *backend.app.voice.livekit_agent* ]] && belongs "$pid"; then
    echo "stopping livekit worker pid $pid"
    kill_tree "$pid"
  fi
done < <(pgrep -f 'backend.app.voice.livekit_agent' || true)
