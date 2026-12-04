#!/usr/bin/env bash
# sync_deps.sh — explicit deploy step: install pinned runtime dependencies.
#
# start_prd.sh no longer runs pip on every start. Run this after pulling
# changes to requirements.txt / constraints.txt, then restart the server.
#
#   scripts/sync_deps.sh          # runtime only (production)
#   scripts/sync_deps.sh --dev    # runtime + tests/lint/browser tooling
#
# Uses the single repo venv ($COMMANDER_VENV_DIR or <repo>/venv), which must
# be Python >= 3.12.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="${COMMANDER_VENV_DIR:-$REPO_ROOT/venv}"
REQ="requirements.txt"
[ "${1:-}" = "--dev" ] && REQ="requirements-dev.txt"

if [ ! -x "$VENV/bin/python" ]; then
    echo "ERROR: venv not found at $VENV — create it: python3.12 -m venv $VENV" >&2
    exit 1
fi
if ! "$VENV/bin/python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)'; then
    echo "ERROR: Commander requires Python 3.12 or newer; $VENV is $("$VENV/bin/python" -V 2>&1)." >&2
    echo "       Recreate it: rm -rf $VENV && python3.12 -m venv $VENV" >&2
    exit 1
fi

echo "Installing $REQ (pinned by constraints.txt) into $VENV …"
"$VENV/bin/pip" install --quiet -r "$REPO_ROOT/$REQ" -c "$REPO_ROOT/constraints.txt"
echo "Done."
