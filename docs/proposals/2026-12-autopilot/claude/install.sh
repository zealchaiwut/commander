#!/usr/bin/env bash
# Install the Commander Claude Code skills + canvas-aware agent prompts into .claude/.
# Run from the repo root on this branch, review `git diff`, then commit.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(git -C "$here" rev-parse --show-toplevel)"
mkdir -p "$root/.claude/skills"
for s in commander-autopilot commander-status commander-usage commander-bulk-create; do
  mkdir -p "$root/.claude/skills/$s"
  cp "$here/skills/$s/SKILL.md" "$root/.claude/skills/$s/SKILL.md"
done
git -C "$root" apply --check "$here/agents.patch" && git -C "$root" apply "$here/agents.patch"
echo "Installed 4 skills and patched ba/coder/tester/reviewer. Next:"
echo "  git add .claude && git rm -r --cached docs/proposals/2026-12-autopilot/claude -q && rm -rf docs/proposals/2026-12-autopilot/claude"
echo "  git commit -m 'Install Commander Claude Code skills and canvas-aware agent prompts'"
