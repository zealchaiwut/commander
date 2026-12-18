"""AC tests for Run header pause/skip backend + contract (issue #2500).
Fake agent spawn only; TestClient in-process; no live HTTP."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402


def _save(tmp_path, rid="r1", status="running", tickets=(1, 2, 3), **kw):
    run = dr.DispatchRun(run_id=rid, sprint_label="sprint-77", tickets=list(tickets),
                         status=status, **kw)
    dr.save_run(run, tmp_path)
    return run


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import server as srv
    from routers import sprints
    monkeypatch.setattr(sprints, "_commander_repo_root", lambda: tmp_path)
    return TestClient(srv.app)


def test_design_contract_valid():
    c = json.loads((ROOT / "references/issue-2500/design-contract.json").read_text())
    assert c["mock"] == "docs/design/commander-ui-revamp/Run.html"
    assert c["canvas"] == "https://claude.ai/artifact/3sSB9qxGdwP4gpLfyZ9kBc#artboard-Run"
    import re
    for s in c["selectors"]:
        assert re.fullmatch(r'\[data-ref="run\.header[^"]*"\]', s)


def test_pause_after_current_finishes_current_and_spawns_no_more(tmp_path):
    run = _save(tmp_path, status="queued")
    spawned = []

    def spawn(step, issue, repo, **kw):
        spawned.append((step, issue))
        if (step, issue) == ("coder", 1):
            dr.request_pause("r1", tmp_path)
        return True, "ok"

    out = dr.execute_run(run, repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    assert out.status == "paused"
    assert spawned == [("coder", 1), ("tester", 1)]  # ticket 1 ran to completion
    assert all(i == 1 for _, i in spawned)


def test_skip_current_terminates_agent_marks_skipped_and_moves_on(tmp_path, monkeypatch):
    run = _save(tmp_path, status="queued", tickets=(1, 2))
    killed = []
    monkeypatch.setattr(dr, "_kill_group", lambda pid: killed.append(pid))
    spawned = []

    class P:
        pid = 4242

    def spawn(step, issue, repo, **kw):
        spawned.append((step, issue))
        if (step, issue) == ("coder", 1):
            dr._ACTIVE_PROCS["r1"] = P()
            dr.request_skip("r1", tmp_path)
            dr._ACTIVE_PROCS.pop("r1", None)
            return False, "killed"
        return True, "ok"

    out = dr.execute_run(run, repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    assert killed == [4242]
    assert out.skipped == [1]
    assert out.failed_issue is None
    assert ("coder", 2) in spawned and ("tester", 2) in spawned
    assert ("tester", 1) not in spawned
    assert out.status == "done"


def test_pause_endpoint_ok_and_idempotent(client, tmp_path):
    _save(tmp_path)
    r1 = client.post("/api/sprints/dispatch/r1/pause")
    assert r1.status_code == 200 and r1.json()["pause_pending"] is True
    r2 = client.post("/api/sprints/dispatch/r1/pause")
    assert r2.status_code == 200 and r2.json()["pause_pending"] is True


def test_skip_endpoint_ok_when_ticket_running(client, tmp_path, monkeypatch):
    monkeypatch.setattr(dr, "_kill_group", lambda pid: None)
    _save(tmp_path, current_issue=1)
    r = client.post("/api/sprints/dispatch/r1/skip")
    assert r.status_code == 200
    assert dr.skip_requested("r1", tmp_path)


def test_endpoints_4xx_and_no_state_change_without_active_run(client, tmp_path):
    _save(tmp_path, rid="done1", status="done")
    for act in ("pause", "skip"):
        r = client.post(f"/api/sprints/dispatch/done1/{act}")
        assert 400 <= r.status_code < 500 and r.json()["detail"]
        r = client.post(f"/api/sprints/dispatch/nope/{act}")
        assert r.status_code == 404
    assert not dr.pause_requested("done1", tmp_path)
    assert not dr.skip_requested("done1", tmp_path)


def test_skip_4xx_when_no_ticket_running(client, tmp_path):
    _save(tmp_path, status="queued", current_issue=None)
    r = client.post("/api/sprints/dispatch/r1/skip")
    assert 400 <= r.status_code < 500
    assert not dr.skip_requested("r1", tmp_path)


def test_stop_endpoint_still_works(client, tmp_path):
    _save(tmp_path)
    r = client.post("/api/sprints/dispatch/r1/stop")
    assert r.status_code == 200
    assert dr.stop_requested("r1", tmp_path)


def test_counts_separate_skipped_and_sum_to_total(tmp_path):
    run = _save(tmp_path, tickets=(1, 2, 3, 4, 5), current_issue=4, failed_issue=3,
                started_by="ui")
    run.skipped = [2]
    run.outcomes.append(dr.StepOutcome(issue=1, step="tester", ok=True, detail=""))
    dr.save_run(run, tmp_path)
    s = dr.run_state("r1", tmp_path)
    c = s["counts"]
    assert (c["done"], c["failed"], c["skipped"], c["running"], c["queued"]) == (1, 1, 1, 1, 1)
    assert c["done"] + c["failed"] + c["skipped"] + c["remaining"] == c["total"] == 5


def test_status_api_exposes_header_fields(client, tmp_path):
    _save(tmp_path, started_by="ui")
    j = client.get("/api/sprints/dispatch/r1").json()
    for k in ("status", "sprint_label", "started_by", "overnight_retries",
              "ticket_statuses", "pause_pending"):
        assert k in j
    assert j["overnight_retries"] == 0 and j["sprint_label"] == "sprint-77"
