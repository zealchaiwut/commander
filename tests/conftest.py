"""Shared pytest configuration for the Commander test suite.

Sets DB_PATH and COMMANDER_DISABLE_NEON before any test module imports
apps.dashboard.db (which hard-exits when DB_PATH is unset).

Also ensures sys.path includes the repo root and apps/dashboard so tests can
import project modules regardless of the working directory pytest is invoked from.
"""
from __future__ import annotations

import os
import re
import sys
import threading
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

# Must run at conftest import time — before test modules import server/db.
# Use = (not setdefault) so this FORCES the test DB even when DB_PATH is already
# exported in the shell (e.g. from sourcing apps/dashboard/.env, which carries
# the relative value DB_PATH=./commander.db that would resolve to the production
# file depending on CWD).  setdefault is a no-op when the var is already set.
_TEST_DB = Path(os.environ.get("COMMANDER_TEST_DB", "/tmp/commander-pytest.db"))
os.environ["DB_PATH"] = str(_TEST_DB)
os.environ.setdefault("COMMANDER_DISABLE_NEON", "1")
# Feature flags default off in config.py; tests opt back in to sign-off/planning/brief.
os.environ.setdefault("COMMANDER_DISABLE_SIGNOFF", "0")
os.environ.setdefault("COMMANDER_DISABLE_PLANNING", "0")
os.environ.setdefault("COMMANDER_DISABLE_SPRINT_GOAL_REQUIRED", "0")
os.environ.setdefault("COMMANDER_DISABLE_BRIEF", "0")

_REPO_ROOT = Path(__file__).parent.parent
_DASHBOARD_DIR = _REPO_ROOT / "apps" / "dashboard"
_SPRINT_MGR_DIR = _REPO_ROOT / "services" / "sprint_manager"
_STATIC_DIR = _DASHBOARD_DIR / "static"

for _p in (str(_REPO_ROOT), str(_SPRINT_MGR_DIR), str(_DASHBOARD_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Single settings_repo module object for both import paths (bare + package).
import settings_repo as _settings_repo  # noqa: E402

sys.modules["services.sprint_manager.settings_repo"] = _settings_repo

import subprocess as _subprocess  # noqa: E402

import pytest  # noqa: E402

import services.sprint_manager.agent_browser_runner as _abr  # noqa: E402


# ── Call budget fixture (issue #1788) ──────────────────────────────────────────

class _BudgetHelper:
    """Return value of call_budget_fixture.

    Tracks gh subprocess calls and arbitrary HTTP call counts recorded by tests.

    Usage::

        def test_my_endpoint(call_budget_fixture):
            # ... drive the endpoint via TestClient ...
            call_budget_fixture.assert_zero_gh()
            call_budget_fixture.assert_call_budget("/api/board", 1)
    """

    def __init__(self) -> None:
        self._gh_calls: list[list] = []
        self._http_calls: list[str] = []

    def _record_gh(self, args: list) -> None:
        self._gh_calls.append(list(args))

    def record_http(self, url: str) -> None:
        """Record a URL as an observed HTTP call (for manual budget tracking)."""
        self._http_calls.append(url)

    def assert_zero_gh(self) -> None:
        """Assert no gh subprocess calls were made since the fixture was created."""
        assert self._gh_calls == [], (
            f"Expected 0 gh subprocess calls, got {len(self._gh_calls)}: "
            f"{self._gh_calls}"
        )

    def assert_call_budget(self, path_pattern: str, max_calls: int) -> None:
        """Assert the number of recorded HTTP calls matching path_pattern is ≤ max_calls.

        Usage::

            call_budget_fixture.record_http("/api/board?project=owner/repo")
            call_budget_fixture.assert_call_budget("/api/board", 1)
        """
        matching = [u for u in self._http_calls if path_pattern in u]
        assert len(matching) <= max_calls, (
            f"Call budget exceeded for '{path_pattern}': "
            f"expected ≤ {max_calls}, got {len(matching)} calls: {matching}"
        )


@pytest.fixture(scope="module")
def static_dashboard_url():
    """Serve apps/dashboard/static on an ephemeral localhost port for browser tests."""
    handler = partial(SimpleHTTPRequestHandler, directory=str(_STATIC_DIR))
    server = HTTPServer(("127.0.0.1", 0), handler)
    host, port = server.server_address
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()


@pytest.fixture(scope="module")
def agent_browser_available():
    """Skip agent-browser tests when the CLI or Chrome is not set up."""
    if not _abr.is_available():
        pytest.skip(
            "agent-browser CLI not available "
            "(install: npm i -g agent-browser && agent-browser install)"
        )


def agent_browser_open(url: str) -> None:
    """Open a URL via agent-browser; assert success."""
    rc, _out, err = _abr.run_cli(["open", url], timeout=60)
    assert rc == 0, f"agent-browser open failed: {err}"


def agent_browser_find(selector: str) -> str:
    """Return stdout from agent-browser find; assert the element exists."""
    rc, out, err = _abr.run_cli(["find", selector], timeout=30)
    assert rc == 0, f"agent-browser find {selector!r} failed: {err}"
    return out


@pytest.fixture
def call_budget_fixture(monkeypatch) -> _BudgetHelper:
    """Shared call-count-budget test harness (issue #1788).

    Monkeypatches subprocess so gh CLI calls are tracked. Exposes
    assert_zero_gh() and assert_call_budget(path_pattern, max_calls).

    Usage::

        def test_board_zero_gh(call_budget_fixture):
            # drive the board endpoint via TestClient ...
            call_budget_fixture.assert_zero_gh()
    """
    helper = _BudgetHelper()
    original_run = _subprocess.run
    original_popen = _subprocess.Popen

    def _patched_run(args, **kwargs):
        if isinstance(args, (list, tuple)) and args and args[0] == "gh":
            helper._record_gh(list(args))
        return original_run(args, **kwargs)

    def _patched_popen(args, **kwargs):
        if isinstance(args, (list, tuple)) and args and args[0] == "gh":
            helper._record_gh(list(args))
        return original_popen(args, **kwargs)

    monkeypatch.setattr(_subprocess, "run", _patched_run)
    monkeypatch.setattr(_subprocess, "Popen", _patched_popen)
    return helper


@pytest.fixture(autouse=True)
def _isolate_settings_repo(tmp_path, monkeypatch):
    """One settings_repo module + per-test JSON fallback (no repo .commander bleed)."""
    import settings_repo

    sys.modules["services.sprint_manager.settings_repo"] = settings_repo
    store = tmp_path / "settings_store.json"
    monkeypatch.setattr(settings_repo, "_fallback_store_path", lambda: store)


# ── GitHub production-write guard: shared module (issue #2961) ───────────────
# The guard now lives in the repo-root gh_write_guard.py so every pytest root
# shares it. _gh_no_prod_write_guard wraps httpx.post/patch/delete, httpx.Client.send
# and subprocess.run/Popen (gh api writes) against the production repo.
from gh_write_guard import (  # noqa: E402,F401
    _PROD_REPO,
    _PROD_REPO_URL_FRAGMENT,
    _GH_SUBPROCESS_WRITE_METHODS,
    _is_gh_api_prod_write,
    _make_client_send_guard,
    _make_gh_subprocess_guard,
    _make_gh_write_guard,
    _gh_no_prod_write_guard,
    _scrub_operator_env,
)


# ── Session-scoped in-repo DB guard (AC6, issue #2047) ────────────────────────

@pytest.fixture(scope="session", autouse=True)
def _assert_db_not_in_repo() -> None:
    """Fail the entire test run immediately if DB_PATH resolves inside the repo.

    This is the belt-and-braces guard that makes a future regression impossible
    to miss: if any code path sets DB_PATH to a repo-internal file, this fixture
    aborts the session before a single test runs so no production database can
    be silently corrupted.
    """
    _repo_root = Path(__file__).parent.parent.resolve()
    _db_path_str = os.environ.get("DB_PATH", "")
    if _db_path_str:
        _db_path = Path(_db_path_str)
        if _db_path.is_absolute():
            try:
                _db_path.relative_to(_repo_root)
                _in_repo = True
            except ValueError:
                _in_repo = False
            if _in_repo:
                pytest.exit(
                    f"\nSAFETY ABORT: DB_PATH is inside the repo working tree!\n"
                    f"  DB_PATH    = {_db_path}\n"
                    f"  Repo root  = {_repo_root}\n"
                    "Tests must never write to a database inside the repo — that "
                    "risks corrupting the production database.  Ensure conftest.py "
                    "forces DB_PATH (os.environ[\"DB_PATH\"] = ...) to a path "
                    "outside the repo before any test module is imported.",
                    returncode=1,
                )
    yield


# ── Test DB schema ───────────────────────────────────────────────────────────

@pytest.fixture(scope="session", autouse=True)
def _init_test_db_schema() -> None:
    """Create the dashboard schema in the test DB once per session.

    TestClient without ``with`` skips the server lifespan, so ``db.init_db()``
    never runs there. In the full suite some earlier test happened to create the
    tables; in a per-ticket subset run (finish_feature.py) on a fresh DB nothing
    did, so /api/agents, the brief API, etc. failed with "no such table" and the
    per-ticket gate refused unrelated tickets (sprint-1049, #2958).
    """
    try:
        import db  # noqa: PLC0415

        db.init_db()
    except Exception as exc:  # never block the run; tests that need it will say why
        sys.stderr.write(f"conftest: test DB init skipped: {exc}\n")


# ── Sprint JSON write guard (issue #2166) ─────────────────────────────────────

# Matches sprint-NNN.json and sprint-NNN-plan.json (but not other files).
_SPRINT_JSON_RE = re.compile(r"^sprint-\d[\w.-]*(?:-plan)?\.json$")


def _find_production_sprints_dir(start: "Path | None" = None) -> Path:
    """Locate the real .commander/sprints/ directory that the live dashboard uses.

    Uses discover_commander_dir (the same resolver the sprint_manager write path
    uses) so the watched directory matches the actual write target in both flat
    and nested clone layouts.  The optional *start* parameter overrides _REPO_ROOT
    and is used by tests to simulate specific directory layouts.
    """
    from services.sprint_manager.commander_paths import discover_commander_dir

    return discover_commander_dir(start or _REPO_ROOT) / "sprints"


# The real .commander/sprints/ directory where production sprint JSON lives.
_REAL_SPRINTS_DIR = _find_production_sprints_dir()


def _real_sprint_file_snapshot() -> frozenset:
    """Snapshot sprint JSON filenames currently in the real .commander/sprints/ dir."""
    if not _REAL_SPRINTS_DIR.exists():
        return frozenset()
    return frozenset(
        p for p in _REAL_SPRINTS_DIR.iterdir()
        if p.is_file() and _SPRINT_JSON_RE.match(p.name)
    )


def _check_leaked_sprint_files(before: frozenset, after: frozenset) -> None:
    """Raise AssertionError if sprint JSON files were written since the snapshot.

    Exported so the regression test (test_2166__sprint_json_write_guard.py) can
    call this helper directly to verify the detection logic is behavioral, not
    a source-regex check (per issue #1746).
    """
    leaked = after - before
    if leaked:
        raise AssertionError(
            f"\nSAFETY ABORT: test wrote sprint JSON to the real .commander/sprints/ directory!\n"
            f"  File(s): {sorted(f.name for f in leaked)}\n"
            "Tests must never write sprint JSON to the production sprints dir — "
            "mock _project_root_path or _commander_dir to redirect writes to tmp_path "
            "(see issue #2166)."
        )


@pytest.fixture(autouse=True)
def _sprint_json_no_real_dir_write():
    """Fail a test that writes sprint JSON to the real .commander/sprints/ directory.

    Takes a filesystem snapshot before and after each test. Any sprint-*.json or
    sprint-*-plan.json file that newly appears in the real sprints directory during
    the test is removed and the test is failed loudly (issue #2166).
    """
    before = _real_sprint_file_snapshot()
    yield
    after = _real_sprint_file_snapshot()
    leaked = after - before
    for leaked_file in leaked:
        leaked_file.unlink(missing_ok=True)
    _check_leaked_sprint_files(before, after)
