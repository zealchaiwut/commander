#!/usr/bin/env bash
# start_prd.sh — Start the PRD dashboard on port 8000 using apps/dashboard/ (master branch).
#
# Writes a PID file to apps/dashboard/prd.pid.
# prd.log is written ONLY by the in-process RotatingFileHandler
# (services.logging.setup_logging). The shell's own stdout/stderr (uvicorn
# access log, tracebacks before logging is set up) go to prd.stdout.log so
# there is exactly one writer per file and rotation never strands shell output
# in a rotated prd.log.N (issue #2409). Under launchd, stdout/stderr go to
# ~/Library/Logs/<label>/ (rotated by newsyslog) and prd.log keeps its single
# in-process writer.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DASHBOARD_DIR="$REPO_ROOT/apps/dashboard"
COMMANDER_ROOT="$REPO_ROOT"

PRD_DIR="$DASHBOARD_DIR"
VENV="$COMMANDER_ROOT/venv"
PID_FILE="$PRD_DIR/prd.pid"
LOG_FILE="$PRD_DIR/prd.log"
STDOUT_LOG="$PRD_DIR/prd.stdout.log"
PORT="${PORT:-8000}"

echo "=== Starting PRD dashboard (port $PORT) ==="

# ── Sanity checks ─────────────────────────────────────────────────────────────
if [ ! -d "$PRD_DIR" ]; then
    echo "ERROR: PRD directory not found: $PRD_DIR"
    exit 1
fi

if [ ! -f "$VENV/bin/uvicorn" ]; then
    echo "ERROR: venv not found at $VENV — run the venv setup first."
    exit 1
fi

# Fail fast on Python < 3.12 (issue #2402).
if ! "$VENV/bin/python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)'; then
    echo "ERROR: Commander requires Python 3.12 or newer; $VENV is $("$VENV/bin/python" -V 2>&1)."
    echo "       Recreate it: rm -rf $VENV && python3.12 -m venv $VENV && scripts/sync_deps.sh"
    exit 1
fi

# Dependencies are NOT installed here. After changing requirements.txt or
# constraints.txt, run scripts/sync_deps.sh as an explicit deploy step.

# Check if already running
if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE")
    if kill -0 "$OLD_PID" 2>/dev/null; then
        echo "PRD is already running (PID $OLD_PID). Use stop_all.sh to stop it first."
        exit 0
    else
        echo "Stale PID file found — removing."
        rm -f "$PID_FILE"
    fi
fi

# ── Ensure ENVIRONMENT=prd in .env ────────────────────────────────────────────
ENV_FILE="$PRD_DIR/.env"
if [ ! -f "$ENV_FILE" ]; then
    echo "ENVIRONMENT=prd" > "$ENV_FILE"
    echo "PORT=$PORT"      >> "$ENV_FILE"
else
    # Ensure ENVIRONMENT is set to prd
    if grep -q '^ENVIRONMENT=' "$ENV_FILE"; then
        sed -i.bak 's/^ENVIRONMENT=.*/ENVIRONMENT=prd/' "$ENV_FILE" && rm -f "${ENV_FILE}.bak"
    else
        echo "ENVIRONMENT=prd" >> "$ENV_FILE"
    fi
fi

# ── Agent tool PATH ───────────────────────────────────────────────────────────
# The dashboard dispatches `claude` subprocesses; the pre-dispatch doctor
# (issue #789) blocks every ticket when the CLI isn't on the server's PATH.
# Restarts from minimal shells (launch agents, CI, tool sandboxes) often lack
# the user-level install dirs, so make sure they're present before launch.
for tooldir in "$HOME/.local/bin" "$HOME/.claude/local"; do
    if [ -d "$tooldir" ] && [[ ":$PATH:" != *":$tooldir:"* ]]; then
        export PATH="$PATH:$tooldir"
    fi
done
if ! command -v claude >/dev/null 2>&1; then
    echo "WARNING: claude CLI not found in PATH — sprint dispatch will be blocked."
fi

# ── Refuse to start when the port is already held ────────────────────────────
# An orphaned uvicorn worker (PPID 1) can keep the port after its parent dies;
# a fresh process would then fail to bind while this script reported success.
if command -v lsof >/dev/null 2>&1; then
    HOLDER=$(lsof -ti "tcp:$PORT" -sTCP:LISTEN 2>/dev/null | head -1 || true)
    if [ -n "$HOLDER" ]; then
        echo "ERROR: port $PORT is already held by PID $HOLDER (orphaned worker?)."
        echo "       Inspect: lsof -i :$PORT -sTCP:LISTEN   then kill it and re-run."
        exit 1
    fi
fi

# ── Launch uvicorn in background ──────────────────────────────────────────────
cd "$PRD_DIR"
ENVIRONMENT=prd "$VENV/bin/uvicorn" server:app --host 0.0.0.0 --port "$PORT" \
    >> "$STDOUT_LOG" 2>&1 &

PID=$!
echo "$PID" > "$PID_FILE"

# Wait for the process to stay alive and start listening before claiming success.
for _ in $(seq 1 30); do
    if ! kill -0 "$PID" 2>/dev/null; then
        rm -f "$PID_FILE"
        echo "ERROR: dashboard process exited during startup. Last log lines:"
        tail -n 20 "$STDOUT_LOG"
        exit 1
    fi
    if command -v lsof >/dev/null 2>&1 && lsof -ti "tcp:$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
        break
    fi
    sleep 1
done
echo "PRD dashboard started (PID $PID, port $PORT)."
echo "Logs: $LOG_FILE (app, rotated in-process); $STDOUT_LOG (process stdout/stderr)"
echo "PID file: $PID_FILE"
