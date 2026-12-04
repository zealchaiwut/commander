#!/usr/bin/env bash
# Run the frontend node tests (tests/frontend/*.test.mjs).
#
# `node --test tests/frontend/` (a bare directory) fails to resolve on newer
# Node, so files are passed explicitly.
#
# tests/frontend/.known-failing lists files that already fail on develop (stale
# tests for removed features). They run non-blocking so their status stays
# visible; every other file gates. Remove a file from the list when it is fixed
# or deleted. Pass --all to make everything blocking.
set -u
cd "$(dirname "$0")/.."

KNOWN=tests/frontend/.known-failing
gate=(); quarantine=()
for f in tests/frontend/*.test.mjs; do
    if [ "${1:-}" != "--all" ] && [ -f "$KNOWN" ] && grep -qxF "$f" "$KNOWN"; then
        quarantine+=("$f")
    else
        gate+=("$f")
    fi
done

if [ "${#quarantine[@]}" -gt 0 ]; then
    echo "── known-failing (non-blocking): ${#quarantine[@]} files"
    node --test "${quarantine[@]}" 2>&1 | grep -E "^ℹ (tests|pass|fail)" || true
fi

echo "── gating: ${#gate[@]} files"
exec node --test "${gate[@]}"
