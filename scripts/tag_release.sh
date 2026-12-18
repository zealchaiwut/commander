#!/usr/bin/env bash
# Tag the commit PRD is running so rollback has a named point.
# Usage: scripts/tag_release.sh [prd-clone-path]   (default: ~/dev/commander/prd)
# Run after each PRD update (git pull) and before restarting the service.
set -euo pipefail
PRD="${1:-$HOME/dev/commander/prd}"
sha=$(git -C "$PRD" rev-parse --short HEAD)
tag="prd-$(date -u +%Y%m%d-%H%M)-$sha"
if git -C "$PRD" tag --points-at HEAD | grep -q '^prd-'; then
  echo "HEAD already tagged: $(git -C "$PRD" tag --points-at HEAD | grep '^prd-' | head -1)"
  exit 0
fi
git -C "$PRD" tag -a "$tag" -m "PRD release $sha"
git -C "$PRD" push origin "$tag" || echo "warning: could not push tag (local tag kept)" >&2
echo "$tag"
