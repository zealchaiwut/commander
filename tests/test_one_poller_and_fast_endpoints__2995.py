"""Issue #2995 — fast endpoints on a realistic fixture DB (TestClient, no live HTTP)."""
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))

import server as srv  # noqa: E402
import db  # noqa: E402
import github_client  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

PROJECT = "zealchaiwut/commander"
RUN = {"run_id": "r1", "status": "running", "repo": PROJECT, "sprint_label": "sprint-1038",
       "started_at": "2026-12-12T00:00:00+00:00", "tickets": [1, 2], "outcomes": [],
       "current_issue": 1, "current_step": "coder"}


def _boom(*a, **k):
    pytest.fail("gh/git called from a local endpoint")


@pytest.fixture
def client(tmp_path):
    import projects
    pj = tmp_path / "projects.json"
    pj.write_text(json.dumps([{"repo": PROJECT, "name": "Commander", "icon": "ti-folder",
                               "color": "blue", "active_sprints": {}}]))
    db.init_db()
    db.set_sync_etag(f"issues:{PROJECT}", "e")
    issues = []
    for n in range(1, 1501):  # ~150 sprints x 10 issues
        sp = f"sprint-{n // 10 + 1}"
        issues.append({"number": 100000 + n, "title": f"t{n}", "state": "closed" if n % 7 else "open",
                       "labels": [{"name": sp, "color": "0E8A16"}, {"name": "UAT", "color": "fff"}],
                       "updatedAt": "2026-12-01T00:00:00Z"})
    db.upsert_issues(PROJECT, issues)
    with patch.object(projects, "PROJECTS_FILE", pj), \
         patch("routers.running_service._active_dispatch_for_project", return_value=dict(RUN)), \
         patch.object(srv, "_any_sprint_running", return_value=None), \
         patch("routers.sprint_history.sprint_reconcile_service.reconcile_project_background"):
        # reconcile runs after the response in production; TestClient would wait on it
        yield TestClient(srv.app)


@pytest.mark.parametrize("url", ["/api/running?project=" + PROJECT, "/api/status", "/api/sidebar"])
def test_ac3_endpoint_under_500ms(client, url):
    client.get(url)  # warm
    with patch.object(github_client, "_run", _boom), patch.object(github_client.subprocess, "run", _boom):
        t = time.perf_counter()
        r = client.get(url)
        dt = time.perf_counter() - t
    assert r.status_code == 200
    assert dt < 0.5, f"{url} took {dt:.3f}s"


def test_ac3_history_first_page_under_1s(client):
    client.get("/api/sprints/history?project=" + PROJECT + "&limit=20")  # warm
    t = time.perf_counter()
    r = client.get("/api/sprints/history?project=" + PROJECT + "&limit=20")
    dt = time.perf_counter() - t
    assert r.status_code == 200
    assert dt < 1.0, f"history took {dt:.3f}s"
