"""Issue #3107 - OV5: provider recorded per dispatch and returned by the APIs."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _start(tmp_path, eff):
    from services.sprint_manager import dispatch_runner as dr
    with patch("services.sprint_manager.llm_slots.effective_provider", return_value=eff), \
         patch.object(dr, "execute_run", lambda *a, **k: None):
        run = dr.start_run("sprint-9", [1], repo="o/r", repo_root=tmp_path, cwd=tmp_path)
    saved = json.loads(dr.run_path(run.run_id, tmp_path).read_text())
    return run, saved


@pytest.mark.parametrize("eff,expected", [("ica", "ica"), ("anthropic", "subscription")])
def test_ac1_dispatch_records_provider_at_start(tmp_path, eff, expected):
    run, saved = _start(tmp_path, eff)
    assert run.provider == expected
    assert saved["provider"] == expected


def test_ac1_running_sprints_and_running_all_return_provider(tmp_path):
    from services.sprint_manager import dispatch_runner as dr, sprint_state
    _start(tmp_path, "ica")
    with patch.object(dr, "_COMMANDER_ROOT", tmp_path):
        out = sprint_state.running_sprints()
    row = next(r for r in out if r["sprint_label"] == "sprint-9")
    assert row["provider"] == "ica"

    import server as srv
    import startup
    from fastapi.testclient import TestClient
    with patch.object(srv, "_all_sprints_running", return_value=[]), \
         patch.object(startup, "_active_dispatch_sprints", return_value=out):
        body = TestClient(srv.app).get("/api/sprints/running-all").json()
    assert body["running"][0]["provider"] == "ica"


def _rows(run, live_provider):
    import server as srv
    from routers import overview
    from fastapi.testclient import TestClient
    proj = {"repo": "o/r", "name": "R", "path": "/tmp/none", "active_sprints": {}}
    live = [{"project": "o/r", "sprint_label": "sprint-9", "provider": live_provider}]
    with patch.object(overview.projects_module, "load_projects", return_value=[proj]), \
         patch.object(overview, "_latest_run", return_value=run), \
         patch.object(srv, "_merge_dispatch_running", return_value=live if run else []):
        r = TestClient(srv.app).get("/api/overview/projects")
    assert r.status_code == 200
    return r.json()["projects"]


@pytest.mark.parametrize("p", ["ica", "subscription"])
def test_ac1_overview_projects_returns_provider(p):
    rows = _rows({"status": "running", "sprint_label": "sprint-9", "provider": p,
                  "started_at": "2026-12-24T00:00:00"}, p)
    assert rows and rows[0]["provider"] == p


def test_ac4_legacy_run_has_no_provider():
    rows = _rows({"status": "running", "sprint_label": "sprint-9",
                  "started_at": "2026-12-24T00:00:00"}, None)
    assert rows and rows[0]["provider"] is None


def test_ac5_idle_project_has_no_provider():
    rows = _rows({"status": "done", "sprint_label": "sprint-9", "provider": "ica",
                  "started_at": "2026-12-24T00:00:00"}, None)
    assert rows and rows[0]["provider"] is None
