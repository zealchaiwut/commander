"""Behavioral AC tests for per-sprint run history endpoint (#2696). No live HTTP."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

import services.sprint_manager.dispatch_runner as dr  # noqa: E402
import services.sprint_manager.overnight_runner as orr  # noqa: E402

LABEL = "sprint-9"
REPO = "owner/repo"


@pytest.fixture
def env(tmp_path, monkeypatch):
    import routers.sprints as rs
    monkeypatch.setattr(rs, "_commander_repo_root", lambda: tmp_path)
    monkeypatch.setattr(dr, "_COMMANDER_ROOT", tmp_path)
    import project_resolver
    monkeypatch.setattr(project_resolver, "resolve_project_repo", lambda p: REPO)
    app = FastAPI()
    app.include_router(rs.router)
    return TestClient(app), tmp_path


def _write(root: Path, name: str, data: dict):
    d = dr.runtime_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(json.dumps(data))


def _disp(rid, status, started, **kw):
    d = {"run_id": rid, "sprint_label": LABEL, "repo": REPO, "status": status,
         "started_at": started, "finished_at": kw.pop("finished_at", "2026-01-01T05:00:00Z"),
         "outcomes": [], "remaining": []}
    d.update(kw)
    return d


def test_list_ordered_newest_first_mixed_kinds(env):
    c, root = env
    _write(root, "dispatch-a.json", _disp("a", "done", "2026-01-01T01:00:00Z"))
    _write(root, "overnight-o1.json", {"overnight_id": "o1", "sprint_label": LABEL, "repo": REPO,
           "status": "stopped", "started_at": "2026-01-01T03:00:00Z", "finished_at": "2026-01-01T04:00:00Z"})
    _write(root, "dispatch-b.json", _disp("b", "done", "2026-01-01T02:00:00Z"))
    _write(root, "dispatch-x.json", {**_disp("x", "done", "2026-01-01T09:00:00Z"), "sprint_label": "other"})
    r = c.get(f"/api/sprints/{LABEL}/runs", params={"project": REPO})
    assert r.status_code == 200
    assert [i["run_id"] for i in r.json()] == ["o1", "b", "a"]
    assert [i["kind"] for i in r.json()] == ["overnight", "dispatch", "dispatch"]


def test_item_fields_and_completed(env):
    c, root = env
    _write(root, "dispatch-a.json", _disp("a", "done", "2026-01-01T01:00:00Z", outcomes=[
        {"issue": 1, "step": "coder", "ok": True}, {"issue": 1, "step": "tester", "ok": True}]))
    item = c.get(f"/api/sprints/{LABEL}/runs", params={"project": REPO}).json()[0]
    for k in ("run_id", "kind", "started_at", "finished_at", "status", "stop_reason", "done", "failed", "remaining"):
        assert k in item
    assert item["stop_reason"] == "completed"
    assert (item["done"], item["failed"], item["remaining"]) == (1, 0, 0)


def test_failed_stop_reason_has_issue_and_step(env):
    c, root = env
    _write(root, "dispatch-f.json", _disp("f", "failed", "2026-01-01T01:00:00Z",
           failed_issue=42, failed_step="test", remaining=[43],
           outcomes=[{"issue": 42, "step": "test", "ok": False}]))
    item = c.get(f"/api/sprints/{LABEL}/runs", params={"project": REPO}).json()[0]
    assert item["stop_reason"] == "failed:42/test"
    assert item["failed"] >= 1


def test_running_has_no_stop_reason(env):
    c, root = env
    _write(root, "dispatch-r.json", _disp("r", "running", "2026-01-01T01:00:00Z", finished_at=None))
    item = c.get(f"/api/sprints/{LABEL}/runs", params={"project": REPO}).json()[0]
    assert not item["stop_reason"]


def test_stop_reasons_stopped_stalled_crashed():
    assert dr.derive_stop_reason({"status": "stopped"}) == "stopped_by_user"
    assert dr.derive_stop_reason({"status": "exhausted"}) == "stalled"
    assert dr.derive_stop_reason({"status": "failed", "error": "runner crashed: boom"}) == "crashed"


def test_stop_reason_persisted_on_save_dispatch(tmp_path):
    run = dr.DispatchRun(run_id="p1", sprint_label=LABEL, repo=REPO, tickets=[1],
                         status="failed", failed_issue=7, failed_step="coder")
    dr.save_run(run, tmp_path)
    data = json.loads(dr.run_path("p1", tmp_path).read_text())
    assert data["stop_reason"] == "failed:7/coder"


def test_stop_reason_persisted_on_save_overnight(tmp_path):
    run = orr.OvernightRun(overnight_id="o9", sprint_label=LABEL, repo=REPO, tickets=[1], status="stopped")
    orr.save_overnight(run, tmp_path)
    data = json.loads(orr.overnight_path("o9", tmp_path).read_text())
    assert data["stop_reason"] == "stopped_by_user"


def test_startup_closes_running_and_leaves_terminal(tmp_path):
    _write(tmp_path, "dispatch-live.json", _disp("live", "running", "2026-01-01T01:00:00Z", finished_at=None))
    _write(tmp_path, "overnight-ol.json", {"overnight_id": "ol", "sprint_label": LABEL, "repo": REPO,
           "status": "dispatching", "started_at": "2026-01-01T01:00:00Z", "finished_at": ""})
    done = _disp("done1", "done", "2026-01-01T01:00:00Z", stop_reason="completed")
    _write(tmp_path, "dispatch-done1.json", done)
    dr.mark_stale_runs_interrupted(tmp_path)
    d = dr.runtime_dir(tmp_path)
    live = json.loads((d / "dispatch-live.json").read_text())
    assert live["stop_reason"] == "server_restart" and live["finished_at"] and live["status"] != "running"
    ov = json.loads((d / "overnight-ol.json").read_text())
    assert ov["stop_reason"] == "server_restart" and ov["finished_at"]
    assert json.loads((d / "dispatch-done1.json").read_text()) == done


def test_empty_and_missing_project(env):
    c, _ = env
    r = c.get(f"/api/sprints/{LABEL}/runs", params={"project": REPO})
    assert r.status_code == 200 and r.json() == []
    assert c.get(f"/api/sprints/{LABEL}/runs").status_code == 422
