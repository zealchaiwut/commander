"""Behavioral AC tests for mobile Dispatch queueing (issue #2938). No live HTTP/agents."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))


@pytest.fixture
def env(tmp_path, monkeypatch):
    import routers.sprints as rs
    import services.sprint_manager.dispatch_runner as dr
    import services.sprint_manager.overnight_queue_service as svc
    from routers import overnight_queue as oqr

    class _Cfg:
        repo_name = "owner/repo"

    monkeypatch.setattr(rs, "_commander_repo_root", lambda: tmp_path)
    monkeypatch.setattr(dr, "load_project_config", lambda cwd: _Cfg())
    monkeypatch.setattr(oqr, "_build_ops", lambda repo, signoff: object())
    state = {"runs": [], "created": []}
    monkeypatch.setattr(dr, "list_dispatch_runs", lambda root, repo=None: list(state["runs"]))

    def fake_create_queue(**kw):
        state["created"].append(kw)
        return {"queue_id": "q123"}

    monkeypatch.setattr(svc, "create_queue", fake_create_queue)
    app = FastAPI()
    app.include_router(rs.router)
    return TestClient(app), state


def _post(client, **extra):
    body = {"all": True, "repo": "owner/repo", **extra}
    return client.post("/api/sprints/sprint-1048/dispatch", json=body)


def test_dispatch_while_running_queues_and_names_running_sprint(env):
    client, st = env
    st["runs"] = [{"run_id": "r1", "sprint_label": "sprint-1047"}]
    r = _post(client, mode="overnight", signoff=True)
    assert r.status_code == 200 and r.status_code != 409
    j = r.json()
    assert j["status"] == "queued"
    assert j["queued_after"] == "sprint-1047"
    assert len(st["created"]) == 1
    c = st["created"][0]
    assert c["sprints"] == ["sprint-1048"] and c["signoff"] is True
    assert c["wait_fn"] is not None and c["wait_fn"]() is False
    st["runs"] = []
    assert c["wait_fn"]() is True


def test_dispatch_while_idle_starts_normally(env):
    client, st = env
    r = _post(client, mode="once", signoff=False)
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "started" and "queued_after" not in j
    c = st["created"][0]
    assert c["wait_fn"] is None and c["max_child_retries"] == 0 and c["signoff"] is False


def test_overnight_mode_enables_child_retries_and_signoff_honoured(env):
    client, st = env
    _post(client, mode="overnight", signoff=True)
    c = st["created"][0]
    assert c["max_child_retries"] > 0 and c["signoff"] is True


def test_invalid_mode_is_readable_400_not_409(env):
    client, _ = env
    r = _post(client, mode="bogus")
    assert r.status_code == 400 and "mode" in r.json()["detail"]


def test_same_sprint_already_running_never_409(env):
    client, st = env
    st["runs"] = [{"run_id": "r9", "sprint_label": "sprint-1048"}]
    r = _post(client, mode="overnight")
    assert r.status_code == 200 and r.json()["reused"] is True
    assert st["created"] == []
