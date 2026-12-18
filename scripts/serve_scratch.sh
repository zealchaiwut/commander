#!/usr/bin/env bash
# Start a scratch dashboard for verifying ticket-create / estimator flows (issue #2961).
# Always runs with COMMANDER_TICKET_SINK=dry-run so nothing reaches GitHub; fake
# issues land in .commander/dry-run-tickets.json. Never use PORT 8000/8001 here.
# Usage: scripts/serve_scratch.sh [PORT]   (default 8765)
set -euo pipefail
PORT="${1:-8765}"
case "$PORT" in 8000|8001) echo "refusing PORT=$PORT (PRD/UAT)" >&2; exit 1;; esac
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/venv/bin/python"; [ -x "$PY" ] || PY="python3"
cd "$ROOT/apps/dashboard"
exec env COMMANDER_TICKET_SINK=dry-run ENVIRONMENT=scratch "$PY" -m uvicorn server:app --host 127.0.0.1 --port "$PORT"
