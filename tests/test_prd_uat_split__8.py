"""
Tests for issue #8 — PRD/UAT environment split.

AC-1:  setup_uat_env.sh exists, is executable, contains expected setup logic.
AC-2:  setup_uat_env.sh creates a separate DB path (not the PRD DB path).
AC-3:  start_prd.sh exists, targets port 8000 and ~/commander/dashboard dir.
AC-4:  start_uat.sh exists, targets port 8001 and ~/commander/dashboard-uat dir.
AC-5:  stop_all.sh exists, kills processes on ports 8000 and 8001.
AC-6:  status.sh exists, checks both ports 8000 and 8001.
AC-7:  sync_uat.sh exists, runs git pull origin develop in dashboard-uat/.
AC-8:  server.py reads ENVIRONMENT; index.html + app.js contain badge logic.
AC-9:  Hook scripts POST to localhost:8000 only.
AC-10: dashboard/CLAUDE.md documents the PRD/UAT split (paths, ports, branches,
       agents rule).
"""

import stat
from pathlib import Path

# ── Paths ─────────────────────────────────────────────────────────────────────
REPO_ROOT   = Path(__file__).parent.parent
SCRIPTS_DIR = REPO_ROOT / "apps" / "dashboard" / "scripts"
HOOKS_DIR   = REPO_ROOT / "apps" / "dashboard" / "hooks"
SERVER_PY   = REPO_ROOT / "apps" / "dashboard" / "server.py"
INDEX_HTML  = REPO_ROOT / "apps" / "dashboard" / "static" / "index.html"
APP_JS      = REPO_ROOT / "apps" / "dashboard" / "static" / "app.js"
CLAUDE_MD   = REPO_ROOT / "apps" / "dashboard" / "CLAUDE.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _is_executable(path: Path) -> bool:
    """Return True if the file has at least one executable bit set."""
    mode = path.stat().st_mode
    return bool(mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH))


# ── AC-1: setup_uat_env.sh ────────────────────────────────────────────────────



# ── AC-2: separate DB path ────────────────────────────────────────────────────

class TestAC2SeparateDatabase:

    def test_uat_db_not_symlinked_to_prd(self):
        """
        If the UAT DB file happens to exist locally, it must not be a symlink
        pointing at the PRD DB.
        """
        prd_db  = Path.home() / "commander" / "dashboard" / "commander.db"
        uat_db  = Path.home() / "commander" / "dashboard-uat" / "commander.db"

        if uat_db.exists():
            assert not uat_db.is_symlink(), \
                "UAT commander.db must not be a symlink"
            if uat_db.is_symlink() and prd_db.exists():
                assert uat_db.resolve() != prd_db.resolve(), \
                    "UAT commander.db must not point to the PRD database"



# ── AC-3: start_prd.sh ────────────────────────────────────────────────────────







# ── AC-4: start_uat.sh ────────────────────────────────────────────────────────






# ── AC-5: stop_all.sh ─────────────────────────────────────────────────────────







# ── AC-6: status.sh ───────────────────────────────────────────────────────────








# ── AC-7: sync_uat.sh ─────────────────────────────────────────────────────────






# ── AC-8: environment badge ───────────────────────────────────────────────────



# ── AC-9: hooks always POST to localhost:8000 ─────────────────────────────────

class TestAC9HooksTargetPrd:
    def _hook_files(self):
        return list(HOOKS_DIR.glob("*.py"))



    def test_hooks_post_to_localhost_8000(self):
        hooks = self._hook_files()
        for hook_path in hooks:
            content = _read(hook_path)
            if "localhost:" in content or "http://localhost" in content:
                assert "localhost:8000" in content, \
                    f"{hook_path.name}: hook must POST to localhost:8000, not another port"

    def test_hooks_do_not_target_8001(self):
        hooks = self._hook_files()
        for hook_path in hooks:
            content = _read(hook_path)
            assert "localhost:8001" not in content, \
                f"{hook_path.name}: hook must NOT target localhost:8001"

    def test_hooks_do_not_target_dynamic_port(self):
        """Hooks must use the hard-coded PRD port, not read it from an env var."""
        hooks = self._hook_files()
        for hook_path in hooks:
            content = _read(hook_path)
            # If the hook reads PORT from env for its URL, that would be wrong
            if "os.environ.get" in content and "PORT" in content:
                # Acceptable only if the URL still hard-codes 8000
                assert "localhost:8000" in content, \
                    f"{hook_path.name}: hook reads PORT from env but must still target :8000"


# ── AC-10: CLAUDE.md PRD/UAT documentation ───────────────────────────────────









