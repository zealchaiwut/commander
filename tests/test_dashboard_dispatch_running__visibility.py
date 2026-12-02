"""API-dispatched sprints show as running on Home, running-all and health.

Found 2026-12-02: lookout sprint-16 and viral-radar sprint-17 ran via
``POST /api/sprints/{label}/dispatch`` while Home said "0 sprints running" and
every project card said idle. ``_all_sprints_running`` only reads the deleted
orchestrator's ``plan.json state=running`` + PID files; dispatch writes
``.commander/runtime/dispatch-*.json`` instead.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_ROOT = REPO_ROOT / "apps" / "dashboard"
for _p in (str(REPO_ROOT), str(DASHBOARD_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")
os.environ.setdefault("COMMANDER_DISABLE_NEON", "1")

import server as srv  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from services.sprint_manager import dispatch_runner as dr  # noqa: E402


def _write_run(root: Path, run_id: str, repo: str, label: str, status: str) -> None:
    rt = root / ".commander" / "runtime"
    rt.mkdir(parents=True, exist_ok=True)
    (rt / f"dispatch-{run_id}.json").write_text(json.dumps({
        "run_id": run_id, "repo": repo, "sprint_label": label, "status": status,
        "started_at": "2026-12-02T04:20:44+00:00", "tickets": [1], "outcomes": [],
    }), encoding="utf-8")


def _fake_root(tmp_path, monkeypatch):
    monkeypatch.setattr(dr, "_COMMANDER_ROOT", tmp_path)
    _write_run(tmp_path, "aaa", "o/viral-radar", "sprint-17", "running")
    _write_run(tmp_path, "bbb", "o/lookout", "sprint-16", "queued")
    _write_run(tmp_path, "ccc", "o/perf-coach", "sprint-9", "done")
    _write_run(tmp_path, "ddd", "o/viral-radar", "sprint-17", "failed")


def test_active_dispatch_sprints_lists_only_active_runs(tmp_path, monkeypatch):
    _fake_root(tmp_path, monkeypatch)
    got = {(r["project"], r["sprint_label"], r["source"]) for r in srv._active_dispatch_sprints()}
    assert got == {("o/viral-radar", "sprint-17", "dispatch"), ("o/lookout", "sprint-16", "dispatch")}


def test_merge_keeps_orchestrator_entries_and_dedupes(tmp_path, monkeypatch):
    _fake_root(tmp_path, monkeypatch)
    orch = [{"project": "o/viral-radar", "sprint_label": "sprint-17", "pid": 42}]
    merged = srv._merge_dispatch_running(orch)
    assert merged[0] == orch[0]  # orchestrator entry wins for the same sprint
    assert [(r["project"], r["sprint_label"]) for r in merged] == [
        ("o/viral-radar", "sprint-17"), ("o/lookout", "sprint-16"),
    ]


def test_running_all_endpoint_includes_dispatch(tmp_path, monkeypatch):
    _fake_root(tmp_path, monkeypatch)
    with patch.object(srv, "_all_sprints_running", return_value=[]):
        body = TestClient(srv.app).get("/api/sprints/running-all").json()
    labels = {(r["project"], r["sprint_label"]) for r in body["running"]}
    assert labels == {("o/viral-radar", "sprint-17"), ("o/lookout", "sprint-16")}


def test_health_running_count_includes_dispatch(tmp_path, monkeypatch):
    _fake_root(tmp_path, monkeypatch)
    with patch("startup._all_sprints_running", return_value=[]):
        assert srv._health_collect_sprints() == {"running_count": 2}


def test_home_card_running_with_elapsed_from_dispatch_start(tmp_path, monkeypatch):
    import aggregate_cache
    import home_service

    aggregate_cache._store.clear()
    running = [{"project": "o/viral-radar", "sprint_label": "sprint-17",
                "source": "dispatch", "started_at": "2026-12-02T04:20:44+00:00"}]
    with patch.object(home_service.github_client, "list_all_open_issues", return_value=[]), \
            patch.object(home_service, "_project_root_path", return_value=tmp_path):
        data = home_service.home_project_data({"repo": "o/viral-radar"}, running, {})
    aggregate_cache._store.clear()
    assert data["status"] == "running"
    assert data["sprint_running"]["label"] == "sprint-17"
    assert data["sprint_running"]["elapsed_sec"] > 0


def test_no_dispatch_runs_changes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(dr, "_COMMANDER_ROOT", tmp_path)
    assert srv._merge_dispatch_running([]) == []
