"""GET /api/status per-project running / needs_attention (issue #2700)."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

from fastapi.testclient import TestClient  # noqa: E402

PROJECTS = [{"repo": "own/alpha", "slug": "alpha"}, {"repo": "own/beta", "slug": "beta"}]
RUN = {"run_id": "r1", "sprint_label": "sprint-1", "status": "running",
       "started_at": "2026-01-01T00:00:00+00:00", "current_issue": 5,
       "current_step": "coder", "outcomes": [], "tickets": [4, 5, 6]}


@pytest.fixture
def client():
    import server  # noqa: PLC0415
    return TestClient(server.app)  # no lifespan (not a context manager)


@pytest.fixture
def base(monkeypatch, tmp_path):
    import project_resolver
    import projects
    from routers import status_projects as sp
    monkeypatch.setattr(projects, "load_projects", lambda: PROJECTS)
    monkeypatch.setattr(project_resolver, "resolve_project_path", lambda p: tmp_path)
    monkeypatch.setattr(sp, "_running", lambda r, root: None)
    monkeypatch.setattr(sp, "_needs_attention", lambda r, root: {
        "failed": [], "ready_to_merge": [], "waiting_uat": [],
        "needs_human": [], "not_ready_drafts": []})
    monkeypatch.setattr("routers.system_service.registered_capabilities", lambda app: [])
    return sp


def _status(client):
    return client.get("/api/status")


def test_all_projects_no_param(client, base):
    r = client.get("/api/status")
    assert r.status_code == 200
    assert [p["project"] for p in r.json()["projects"]] == ["own/alpha", "own/beta"]


def test_single_project(client, base):
    r = client.get("/api/status", params={"project": "own/beta"})
    assert r.status_code == 200
    assert [p["project"] for p in r.json()["projects"]] == ["own/beta"]


def test_unknown_project_404(client, base):
    r = client.get("/api/status", params={"project": "own/nope"})
    assert r.status_code == 404
    assert "nope" in r.text


def test_resolver_used_for_paths(client, base, monkeypatch, tmp_path):
    import project_resolver
    seen = []
    monkeypatch.setattr(project_resolver, "resolve_project_path",
                        lambda p: seen.append(p) or tmp_path)
    client.get("/api/status")
    assert {"own/alpha", "own/beta"} <= set(seen)


def test_running_populated(client, base, monkeypatch, tmp_path):
    monkeypatch.undo()  # drop base stubs; re-stub minimal below
    from routers import status_projects as sp
    with patch("services.sprint_manager.dispatch_runner.list_dispatch_runs",
               return_value=[dict(RUN)]), \
         patch("services.sprint_manager.dispatch_runner._dispatch_counts",
               return_value=(1, 0, 2)):
        run = sp._running("own/alpha", tmp_path)
    for k in ("label", "run_id", "kind", "done", "failed", "running", "queued",
              "current_issue", "current_step", "elapsed"):
        assert k in run
    assert (run["label"], run["run_id"], run["current_issue"], run["current_step"]) == (
        "sprint-1", "r1", 5, "coder")
    assert (run["done"], run["failed"], run["running"], run["queued"]) == (1, 0, 1, 1)


def test_running_empty_is_null(client, base):
    p = client.get("/api/status").json()["projects"][0]
    assert "running" in p and p["running"] is None


def test_needs_attention_populated(tmp_path):
    from routers import status_projects as sp
    issues = [
        {"number": 1, "title": "f", "labels": [{"name": "needs-rework"}]},
        {"number": 2, "title": "u", "labels": [{"name": "UAT"}]},
        {"number": 3, "title": "h", "labels": [{"name": "needs-human"}]},
    ]
    sprints = {"ready_to_merge": [{"label": "sprint-9"}], "draft": [{"label": "sprint-10", "state": "draft"}]}
    from routers import brief_service as bs
    with patch("db.get_mirrored_issues", return_value=issues), \
         patch.object(sp, "_failure_reasons", return_value={1: "tester failed"}), \
         patch.object(bs, "_sprints_in_state",
                      side_effect=lambda db, states, repo, slug:
                      sprints["ready_to_merge"] if "ready_to_merge" in states else sprints["draft"]), \
         patch.object(bs, "_sprint_goal", return_value=""), \
         patch("github_client.sprint_ready_to_merge", return_value=True):
        na = sp._needs_attention("own/alpha", tmp_path)
    assert na["failed"] == [{"issue": 1, "title": "f", "reason": "tester failed"}]
    assert [e["issue"] for e in na["waiting_uat"]] == [2]
    assert [e["issue"] for e in na["needs_human"]] == [3]
    assert na["ready_to_merge"] == [{"label": "sprint-9"}]
    assert na["not_ready_drafts"] == [{"label": "sprint-10", "state": "draft"}]


def test_needs_attention_empty_lists(client, base):
    na = client.get("/api/status").json()["projects"][0]["needs_attention"]
    assert na == {"failed": [], "ready_to_merge": [], "waiting_uat": [],
                  "needs_human": [], "not_ready_drafts": []}


def test_needs_attention_empty_real_function(tmp_path):
    from routers import status_projects as sp
    from routers import brief_service as bs
    with patch("db.get_mirrored_issues", return_value=[]), \
         patch.object(sp, "_failure_reasons", return_value={}), \
         patch.object(bs, "_sprints_in_state", return_value=[]):
        na = sp._needs_attention("own/alpha", tmp_path)
    assert all(na[k] == [] for k in
               ("failed", "ready_to_merge", "waiting_uat", "needs_human", "not_ready_drafts"))


def test_usage_and_slots_absent(client, base):
    body = client.get("/api/status").json()
    assert "usage" not in body and "ica_slots" not in body


def test_usage_and_slots_present(client, base, monkeypatch):
    monkeypatch.setattr("routers.system_service.registered_capabilities",
                        lambda app: ["usage_summary", "llm_slots"])
    with patch("routers.usage.get_usage_summary", return_value={"u": 1}), \
         patch("services.sprint_manager.llm_slots.snapshot", return_value={"s": 2}):
        r = client.get("/api/status")
    assert r.status_code == 200
    body = r.json()
    assert body["usage"] == {"u": 1} and body["ica_slots"] == {"s": 2}
