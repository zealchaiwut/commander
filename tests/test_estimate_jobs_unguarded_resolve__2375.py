"""Tests for issue #2375: run_sprint_estimate / run_issue_estimate must fail the job,
not the ASGI cycle, when resolve_project_path raises."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import routers.estimate_jobs as ej


@pytest.fixture(autouse=True)
def _clean(tmp_path, monkeypatch):
    ej._estimate_jobs.clear()
    monkeypatch.setattr(ej, "_jobs_dir", lambda: tmp_path)
    yield
    ej._estimate_jobs.clear()


def _unresolvable(_repo):
    raise HTTPException(status_code=404, detail="Project 'test/repo' not found")


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(ej.router)
    return TestClient(app)


def test_ac1_sprint_estimate_marks_job_failed_when_resolve_raises(client):
    """AC1: sprint path — mirror returns issues (no raise), resolver 404s -> job failed."""
    with patch.object(ej.github_client, "list_open_issues_with_body", return_value=[]), \
         patch.object(ej, "_project_root_path", side_effect=_unresolvable), \
         patch.object(ej, "_server", return_value=MagicMock()):
        r = client.post("/api/sprints/sprint-7/estimate?project=test/repo")
        assert r.status_code == 202
        job = client.get(f"/api/estimate-jobs/{r.json()['job_id']}").json()
    assert job["status"] == "failed"
    assert "test/repo" in job["error"]


def test_ac1_issue_estimate_marks_job_failed_when_resolve_raises():
    """AC1: single-issue path wraps the resolver too."""
    job_id = ej.create_estimate_job(42, "test/repo")
    srv = MagicMock()
    srv._ei_fetch_issue.return_value = {"title": "t", "body": "b"}
    srv._ei_run_estimator.return_value = ({"size": "M", "minutes": 15}, None)
    with patch.object(ej, "_server", return_value=srv), \
         patch.object(ej, "_project_root_path", side_effect=_unresolvable):
        ej.run_issue_estimate(job_id, 42, "test/repo")
    job = ej._estimate_jobs[job_id]
    assert job["status"] == "failed"
    assert "test/repo" in job["error"]


def test_ac3_regression_polluted_mirror_still_returns_202(client, tmp_path, monkeypatch):
    """AC3: a pre-populated mirror row for test/repo + unresolvable project -> still 202."""
    # Simulate a polluted mirror: issue listing succeeds without hitting gh.
    polluted = [{"number": 1, "labels": [{"name": "sprint-7"}], "body": "x", "title": "t"}]
    with patch.object(ej.github_client, "list_open_issues_with_body", return_value=polluted), \
         patch.object(ej, "_project_root_path", side_effect=_unresolvable), \
         patch.object(ej, "_server", return_value=MagicMock()):
        r = client.post("/api/sprints/sprint-7/estimate?project=test/repo")
        assert r.status_code == 202
        job = client.get(f"/api/estimate-jobs/{r.json()['job_id']}").json()
    assert job["status"] == "failed"
