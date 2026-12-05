#!/usr/bin/env bash
# One command from "I edited data/profile/" to "the RAG still answers correctly":
#   1. start the Worker locally (`wrangler dev`, DEV_MODE on: /api/embed open, no rate limit)
#   2. rebuild worker/src/index.json, only if the Markdown or the embedding model changed
#   3. wait until the local Worker serves that index
#   4. run the end-to-end eval; a failure fails the script (CI then refuses to deploy)
#   5. refresh docs/recorded.json, the page's fallback when the Worker can't be reached
#
# Works locally (Git Bash / macOS / Linux, after `npx wrangler login`) and in CI, where
# CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID authenticate the Workers AI calls.
# Spends free AI quota: ~20 embeddings if the index is rebuilt, plus ~5 neurons per eval question.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PYTHON:-python}"
PORT="${PORT:-8787}"
API="http://127.0.0.1:$PORT"
LOG="$ROOT/.wrangler-dev-build.log"
export PYTHONIOENCODING=utf-8  # Catalan and Spanish answers on a Windows console

cd "$ROOT"

# DEV_MODE only ever lives in worker/.dev.vars (gitignored, never deployed).
if ! grep -qs '^DEV_MODE=true' worker/.dev.vars; then
  printf '\nDEV_MODE=true\n' >> worker/.dev.vars
fi

# A leftover local Worker on the same port would answer instead of ours (on Windows two can bind it).
if curl -s -m 3 -o /dev/null "$API/"; then
  echo "Something is already listening on $API. Stop it (or set PORT=...) and try again." >&2
  exit 1
fi

stop_worker() {
  kill "$DEV_PID" 2>/dev/null || true
  # On Windows, killing the bash job leaves node (wrangler) and workerd running, and wrangler
  # restarts workerd if only that is killed: kill each listener's parent tree, then the listener.
  if command -v taskkill >/dev/null 2>&1; then
    for pid in $(netstat -ano | grep -E ":$PORT .*LISTENING" | awk '{print $NF}' | tr -d '\r' | sort -u); do
      parent="$(powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter 'ProcessId=$pid').ParentProcessId" | tr -d '\r')"
      [ -n "$parent" ] && taskkill //PID "$parent" //T //F >/dev/null 2>&1 || true
      taskkill //PID "$pid" //T //F >/dev/null 2>&1 || true
    done
  fi
}

echo "Starting wrangler dev on port $PORT (log: $LOG)"
(cd worker && npx wrangler dev --ip 127.0.0.1 --port "$PORT" >"$LOG" 2>&1) &
DEV_PID=$!
trap stop_worker EXIT

wait_for() {  # wait_for <description> <command...>: retry for up to 2 minutes
  local what="$1"; shift
  for _ in $(seq 1 60); do
    if "$@" >/dev/null 2>&1; then return 0; fi
    sleep 2
  done
  echo "Timed out waiting for $what. Last lines of $LOG:" >&2
  tail -20 "$LOG" >&2
  return 1
}

served_index_is_current() {
  # The Worker hot-reloads after index.json changes: compare its createdAt with the file's.
  "$PY" -c '
import json, sys, urllib.request
on_disk = json.load(open(sys.argv[1], encoding="utf-8"))["createdAt"]
served = json.load(urllib.request.urlopen(sys.argv[2] + "/api/index", timeout=10))["createdAt"]
sys.exit(on_disk != served)
' worker/src/index.json "$API"
}

wait_for "wrangler dev to start" curl -fsS -m 10 "$API/api/index"

"$PY" -m ingest.build_index --if-stale --embed-url "$API/api/embed"
wait_for "the Worker to load the new index" served_index_is_current

"$PY" -m eval.run_eval --api "$API"

# Only after the eval passed: refresh the recorded answers the page falls back to when the Worker
# can't be reached (only if the index or the example questions changed).
"$PY" -m ingest.recording --if-stale --api "$API"
