"""Behavioral AC tests for same-sprint run reuse / 409 (#2697). No live HTTP, no lifespan."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

import services.sprint_manager.dispatch_runner as dr  # noqa: E402
import services.sprint_manager.overnight_runner as orr  # noqa: E402

REPO = "owner/repo"
OTHER_REPO = "owner/other"


class _Run:
    def __init__(self, label):
        self.label = label

    def to_dict(self):
        return {"run_id": "new-run", "sprint_label": self.label, "status": "queued"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    import routers.sprints as rs
    monkeypatch.setattr(rs, "_commander_repo_root", lambda: tmp_path)
    monkeypatch.setattr(dr, "_COMMANDER_ROOT", tmp_path)
    monkeypatch.setattr(dr, "load_project_config", lambda cwd: SimpleNamespace(repo_name=REPO))
    monkeypatch.setattr(rs, "_resolve_dispatch_tickets", lambda *a, **k: [1])
    monkeypatch.setattr(rs, "_ensure_sprint_branch_best_effort", lambda *a, **k: None)
    monkeypatch.setattr("services.sprint_manager.sprint_branch.ensure_sprint_branch",
                        lambda *a, **k: None)
    calls = {"dispatch": 0, "overnight": 0}

    def fake_start(label, *a, **k):
        calls["dispatch"] += 1
        return _Run(label)

    def fake_overnight(label, *a, **k):
        calls["overnight"] += 1
        return _Run(label)

    monkeypatch.setattr(dr, "start_run", fake_start)
    monkeypatch.setattr(orr, "start_overnight", fake_overnight)
    app = FastAPI()
    app.include_router(rs.router)
    return TestClient(app), tmp_path, calls


def _active(root: Path, rid, label, repo=REPO, status="running"):
    d = dr.runtime_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"dispatch-{rid}.json").write_text(json.dumps({
        "run_id": rid, "sprint_label": label, "repo": repo, "status": status,
        "started_at": "2026-01-01T00:00:00Z", "outcomes": [], "remaining": []}))


ENDPOINTS = ["dispatch", "overnight"]


@pytest.mark.parametrize("ep", ENDPOINTS)
def test_same_sprint_reuses_existing_run(env, ep):
    c, root, calls = env
    _active(root, "run-A", "sprint-A")
    r = c.post(f"/api/sprints/sprint-A/{ep}", json={"repo": REPO})
    assert r.status_code == 200
    assert r.json()["reused"] is True
    assert r.json()["run_id"] == "run-A"
    assert calls == {"dispatch": 0, "overnight": 0}


@pytest.mark.parametrize("ep", ENDPOINTS)
def test_other_sprint_same_project_409(env, ep):
    c, root, calls = env
    _active(root, "run-A", "sprint-A")
    r = c.post(f"/api/sprints/sprint-B/{ep}", json={"repo": REPO})
    assert r.status_code == 409
    body = r.json()
    assert body["running_label"] == "sprint-A"
    assert body["run_id"] == "run-A"
    assert calls == {"dispatch": 0, "overnight": 0}


@pytest.mark.parametrize("ep", ENDPOINTS)
def test_no_conflict_starts_new_run(env, ep):
    c, root, calls = env
    r = c.post(f"/api/sprints/sprint-A/{ep}", json={"repo": REPO})
    assert r.status_code == 200
    assert not r.json().get("reused")
    assert r.json()["run_id"] == "new-run"
    assert calls["dispatch" if ep == "dispatch" else "overnight"] == 1


@pytest.mark.parametrize("ep", ENDPOINTS)
def test_other_project_run_ignored(env, ep):
    c, root, calls = env
    _active(root, "run-X", "sprint-A", repo=OTHER_REPO)
    _active(root, "run-Y", "sprint-B", repo=OTHER_REPO)
    for label in ("sprint-A", "sprint-B"):
        r = c.post(f"/api/sprints/{label}/{ep}", json={"repo": REPO})
        assert r.status_code == 200
        assert not r.json().get("reused")
        assert r.json()["run_id"] == "new-run"


@pytest.mark.parametrize("ep", ENDPOINTS)
def test_finished_run_does_not_block(env, ep):
    c, root, calls = env
    _active(root, "run-A", "sprint-A", status="done")
    r = c.post(f"/api/sprints/sprint-B/{ep}", json={"repo": REPO})
    assert r.status_code == 200
    assert not r.json().get("reused")
