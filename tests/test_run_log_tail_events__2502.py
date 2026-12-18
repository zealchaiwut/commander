"""AC tests for Run log tail + events timeline + idle state backend (issue #2502).
TestClient in-process; no live HTTP."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import server as srv
    from routers import sprints
    monkeypatch.setattr(sprints, "_commander_repo_root", lambda: tmp_path)
    monkeypatch.setattr(dr, "_COMMANDER_ROOT", tmp_path)
    return TestClient(srv.app)


def _run(rid, **kw):
    return dr.DispatchRun(run_id=rid, sprint_label="sprint-77", tickets=[5], **kw)


def test_design_contract():
    c = json.loads((ROOT / "references/issue-2502/design-contract.json").read_text())
    assert c["mock"] == "docs/design/commander-ui-revamp/Run.html"
    assert c["canvas"] == "https://claude.ai/artifact/3sSB9qxGdwP4gpLfyZ9kBc#artboard-Run"
    import re
    for s in c["selectors"]:
        assert re.fullmatch(r'\[data-ref="run\.(log-tail|events)"\]', s)


def test_events_shape_and_order_with_babysitter_reset_and_failure(client, tmp_path):
    prev = _run("r0", status="failed", started_at="2026-01-01T10:00:00Z",
                finished_at="2026-01-01T10:05:00Z", started_by="ui")
    prev.failed_issue = 5
    dr.save_run(prev, tmp_path)
    cur = _run("r1", status="failed", started_at="2026-01-01T10:10:00Z",
               finished_at="2026-01-01T10:20:00Z", started_by="api")
    cur.outcomes = [dr.StepOutcome(issue=5, step="tester", ok=False, detail="boom",
                                   finished_at="2026-01-01T10:15:00Z")] \
        if "finished_at" in getattr(dr.StepOutcome, "__dataclass_fields__", {}) else []
    dr.save_run(cur, tmp_path)
    rt = dr.runtime_dir(tmp_path)
    (rt / "overnight-o1.json").write_text(json.dumps(
        {"overnight_id": "o1", "dispatch_run_ids": ["r0", "r1"]}))
    if not cur.outcomes:
        d = json.loads(dr.run_path("r1", tmp_path).read_text())
        d["outcomes"] = [{"issue": 5, "step": "tester", "ok": False, "detail": "boom",
                          "finished_at": "2026-01-01T10:15:00Z"}]
        dr.run_path("r1", tmp_path).write_text(json.dumps(d))
    r = client.get("/api/sprints/dispatch/r1/events")
    assert r.status_code == 200
    evs = r.json()["events"]
    assert [e["type"] for e in evs] == ["dispatched", "babysitter_reset", "failure"]
    assert evs[0]["dispatcher"] == "api"
    assert "5" in evs[1]["message"]
    assert "boom" in evs[2]["message"]
    assert all({"type", "at"} <= set(e) for e in evs)
    assert [e["at"] for e in evs] == sorted(e["at"] for e in evs)


def test_events_no_failures_only_dispatched(client, tmp_path):
    dr.save_run(_run("r2", status="running", started_at="2026-01-01T10:00:00Z", started_by="ui"), tmp_path)
    evs = client.get("/api/sprints/dispatch/r2/events").json()["events"]
    assert [e["type"] for e in evs] == ["dispatched"]


def test_events_unknown_run_404(client):
    assert client.get("/api/sprints/dispatch/nope/events").status_code == 404


def test_idle_endpoint_last_run_and_empty(client, tmp_path, monkeypatch):
    from routers import sprints
    import project_resolver
    import routers.brief_service as bs
    monkeypatch.setattr(project_resolver, "resolve_project_repo", lambda p: "o/r")
    monkeypatch.setattr(bs, "_build_up_next", lambda db, repo, slug: None)
    r = client.get("/api/run/idle", params={"project": "o/r"})
    assert r.status_code == 200
    assert r.json()["last_run"] is None and r.json()["next_sprint"] is None
    run = _run("r3", status="done", started_at="2026-01-01T10:00:00Z",
               finished_at="2026-01-01T11:00:00Z", repo="o/r")
    dr.save_run(run, tmp_path)
    monkeypatch.setattr(bs, "_build_up_next", lambda db, repo, slug: {"label": "sprint-80", "ready": True, "ticket_count": 3})
    j = client.get("/api/run/idle", params={"project": "o/r"}).json()
    assert j["last_run"]["status"] == "done" and j["last_run"]["sprint_label"] == "sprint-77"
    assert j["last_run"]["finished_at"] == "2026-01-01T11:00:00Z"
    assert j["next_sprint"]["label"] == "sprint-80"
