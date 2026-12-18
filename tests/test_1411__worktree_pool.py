"""Tests for the warm git worktree pool (issue #1411).

Each test function maps to one acceptance criterion.

Rewritten in issue #2035 to match the shared-venv-cache design: the pool builds
ONE persistent venv under venv-cache/ (keyed by requirements hash) and symlinks
each slot to it, instead of creating a separate venv per slot.
"""
from __future__ import annotations

from unittest.mock import MagicMock

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pool(tmp_path, slots=2, base_branch="sprint/sprint-1", requirements=None):
    """Return a WorktreePool wired to tmp_path with mocked git operations."""
    from services.sprint_manager.worktree_pool import WorktreePool
    pool_dir = tmp_path / ".commander" / "runtime" / "worktree-pool"
    repo_root = tmp_path / "repo"
    repo_root.mkdir(parents=True, exist_ok=True)
    return WorktreePool(
        pool_dir=pool_dir,
        repo_root=repo_root,
        base_branch=base_branch,
        slots=slots,
        requirements_file=requirements,
    )


def _success(*_args, **_kwargs):
    """Stub returning a successful subprocess result."""
    m = MagicMock()
    m.returncode = 0
    m.stdout = ""
    m.stderr = ""
    return m


def _fail(*_args, **_kwargs):
    """Stub returning a failed subprocess result."""
    m = MagicMock()
    m.returncode = 1
    m.stdout = ""
    m.stderr = "error"
    return m


def _stamp_slots(pool):
    """Create slot dirs + .git files on disk so _slot_healthy() returns True.

    acquire() added a health-check guard (issue #2032) that requires each slot
    directory to exist with a .git file before dispatch. Since subprocess is
    mocked in tests the real `git worktree add` never runs, so we stamp the
    minimal on-disk structure here instead.
    """
    for i in range(pool.slots):
        slot = pool.pool_dir / f"slot-{i}"
        slot.mkdir(parents=True, exist_ok=True)
        (slot / ".git").write_text("gitdir: ../../.git/worktrees/slot-0\n")


# ---------------------------------------------------------------------------
# AC1 — K worktrees created under worktree-pool/ at sprint start
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC2 — One shared venv built once under venv-cache/ and reused across slots
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC3 — Each dispatch gets exactly one free worktree; no double-assignment
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC4 — Worktree reset on ticket completion before returning to pool
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC5 — All worktrees removed at sprint end
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC6 — Orphan reconciliation on startup
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC7 — Additional dispatches queue/wait when all K slots are occupied
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC8 — Two coders have no working-tree interference
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC1 (cap) — Hard cap of 4 worktrees even when max_coder_slots > 4
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# max_coder_slots in SprintConfig
# ---------------------------------------------------------------------------

class TestMaxCoderSlotsConfig:
    """max_coder_slots is a SprintConfig field (Optional[int], default None)."""



    def test_max_coder_slots_in_settings_schema(self):
        from services.sprint_manager.settings_schema import KNOWN_FIELDS
        assert "max_coder_slots" in KNOWN_FIELDS
        assert KNOWN_FIELDS["max_coder_slots"]["default"] == 2
        assert KNOWN_FIELDS["max_coder_slots"]["secret"] is False
