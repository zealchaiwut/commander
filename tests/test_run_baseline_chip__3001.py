"""Backend half of #3001: /api/run/idle exposes the last run's failure reason. In-process."""
from __future__ import annotations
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
    import project_resolver
    import routers.brief_service as bs
    monkeypatch.setattr(sprints, "_commander_repo_root", lambda: tmp_path)
    monkeypatch.setattr(dr, "_COMMANDER_ROOT", tmp_path)
    monkeypatch.setattr(project_resolver, "resolve_project_repo", lambda p: "o/r")
    monkeypatch.setattr(bs, "_build_up_next", lambda db, repo, slug: None)
    return TestClient(srv.app)


def test_failed_run_reason_and_done_has_none(client, tmp_path):
    run = dr.DispatchRun(run_id="a", sprint_label="sprint-1", tickets=[5], status="failed",
                         started_at="2026-01-01T10:00:00Z", finished_at="2026-01-01T11:00:00Z", repo="o/r")
    run.outcomes = [dr.StepOutcome(issue=5, step="tester", ok=False, detail="3 tests failed")]
    dr.save_run(run, tmp_path)
    lr = client.get("/api/run/idle", params={"project": "o/r"}).json()["last_run"]
    assert lr["status"] == "failed" and lr["reason"] == "tester 3 tests failed"
    done = dr.DispatchRun(run_id="b", sprint_label="sprint-2", tickets=[5], status="done",
                          started_at="2026-02-01T10:00:00Z", finished_at="2026-02-01T11:00:00Z", repo="o/r")
    dr.save_run(done, tmp_path)
    lr = client.get("/api/run/idle", params={"project": "o/r"}).json()["last_run"]
    assert lr["status"] == "done" and lr["reason"] is None
