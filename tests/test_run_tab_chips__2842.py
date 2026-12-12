"""AC test for issue #2842: events endpoint returns dispatch, reset, timeout, failure in time order."""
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


def test_events_endpoint_dispatch_reset_timeout_failure_in_time_order(client, tmp_path):
    prev = dr.DispatchRun(run_id="r0", sprint_label="sprint-77", tickets=[5], status="failed",
                          started_at="2026-01-01T09:41:00Z", finished_at="2026-01-01T10:02:00Z", started_by="claude")
    prev.failed_issue = 5
    dr.save_run(prev, tmp_path)
    cur = dr.DispatchRun(run_id="r1", sprint_label="sprint-77", tickets=[5], status="failed",
                         started_at="2026-01-01T10:03:00Z", finished_at="2026-01-01T10:40:00Z", started_by="claude")
    dr.save_run(cur, tmp_path)
    p = dr.run_path("r1", tmp_path)
    d = json.loads(p.read_text())
    d["outcomes"] = [
        {"issue": 5, "step": "coder", "ok": False, "detail": "no output or heartbeat for 600s",
         "finished_at": "2026-01-01T10:10:00Z"},
        {"issue": 5, "step": "coder", "ok": False, "detail": "exceeded 1800s",
         "finished_at": "2026-01-01T10:19:00Z"},
        {"issue": 5, "step": "tester", "ok": False, "detail": "3 tests failed",
         "finished_at": "2026-01-01T10:36:00Z"},
    ]
    p.write_text(json.dumps(d))
    (dr.runtime_dir(tmp_path) / "overnight-o1.json").write_text(
        json.dumps({"overnight_id": "o1", "dispatch_run_ids": ["r0", "r1"]}))
    r = client.get("/api/sprints/dispatch/r1/events")
    assert r.status_code == 200
    evs = r.json()["events"]
    assert [e["type"] for e in evs] == ["dispatched", "babysitter_reset", "heartbeat_expired", "timeout", "failure"]
    assert [e["at"] for e in evs] == sorted(e["at"] for e in evs)
