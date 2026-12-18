"""Issue #2850 — five polled endpoints are pure local and report stale_since."""
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))

import server as srv  # noqa: E402
import db  # noqa: E402
import github_client  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

PROJECT = "zealchaiwut/commander"
URLS = [
    "/api/version",
    "/api/sidebar",
    f"/api/running?project={PROJECT}",
    f"/api/run/idle?project={PROJECT}",
    "/api/status",
]


def _boom(*a, **k):
    pytest.fail("gh/git helper called from a pure-local endpoint")


RUN = {"run_id": "r1", "status": "running", "repo": PROJECT, "sprint_label": "sprint-1038",
       "started_at": "2026-12-12T00:00:00+00:00", "tickets": [1, 2], "outcomes": [],
       "current_issue": 1, "current_step": "coder"}


@pytest.fixture
def client(tmp_path):
    # Self-contained local state so the tests pass in a bare worktree: a
    # projects.json fixture and a mirror sync_state row for the project.
    import json
    import projects
    pj = tmp_path / "projects.json"
    pj.write_text(json.dumps([{"repo": PROJECT, "name": "Commander", "icon": "ti-folder",
                               "color": "blue", "active_sprints": {}}]))
    db.init_db()  # bare-worktree DB has no tables; the server does this at startup
    db.set_sync_etag(f"issues:{PROJECT}", "e")
    # A dispatch is running: fixture runtime JSON record (no gh needed).
    with patch.object(projects, "PROJECTS_FILE", pj), patch("routers.running_service._active_dispatch_for_project", return_value=dict(RUN)), \
         patch.object(srv, "_any_sprint_running", return_value=None):
        yield TestClient(srv.app)


def _iso(delta_s):
    return (datetime.now(timezone.utc) - timedelta(seconds=delta_s)).isoformat()


def _block_gh():
    return (
        patch.object(github_client, "_run", _boom),
        patch.object(github_client, "_run_json", _boom, create=True),
        patch.object(github_client.subprocess, "run", _boom),
    )


def test_pure_local__gh_and_git_raise_endpoints_still_200(client):
    p1, p2, p3 = _block_gh()
    with p1, p2, p3:
        for u in URLS:
            r = client.get(u)
            assert r.status_code == 200, (u, r.text[:200])
            assert isinstance(r.json(), dict)


def test_pure_local__stale_since_when_mirror_older_than_5min(client):
    old = _iso(3600)
    with patch.object(db, "get_sync_updated_at", return_value=old):
        for u in URLS:
            body = client.get(u).json()
            assert body.get("stale_since") == old, u


def test_pure_local__no_stale_since_when_mirror_fresh(client):
    with patch.object(db, "get_sync_updated_at", return_value=_iso(10)):
        for u in URLS:
            assert "stale_since" not in client.get(u).json(), u


def test_pure_local__each_endpoint_under_500ms(client):
    for u in URLS:
        client.get(u)  # warm
    p1, p2, p3 = _block_gh()
    with p1, p2, p3:
        for u in URLS:
            t = time.perf_counter()
            assert client.get(u).status_code == 200
            assert (time.perf_counter() - t) < 0.5, u


def test_pure_local__handlers_never_call_gh_helper(client):
    calls = []

    def spy(*a, **k):
        calls.append(a)
        pytest.fail("gh helper invoked")

    names = [n for n in ("_run", "_run_json", "list_issues", "list_prs", "_gh_json")
             if hasattr(github_client, n)]
    patches = [patch.object(github_client, n, spy) for n in names]
    for p in patches:
        p.start()
    try:
        for u in URLS:
            assert client.get(u).status_code == 200, u
    finally:
        for p in patches:
            p.stop()
    assert calls == []


def test_pure_local__all_project_repos_reads_only_local_state_no_git():
    from routers import mirror_staleness as ms
    import projects
    db.set_sync_etag("issues:acme/widgets", "e1")
    with patch.object(projects, "load_projects", _boom), \
         patch.object(github_client, "repo", _boom), \
         patch.object(github_client.subprocess, "run", _boom):
        assert "acme/widgets" in ms.all_project_repos()


def test_pure_local__no_projects_file_no_git_fallback_any_endpoint(client, tmp_path):
    """Bare worktree: no projects.json must not trigger git/gh or write the file."""
    import projects
    missing = tmp_path / "absent-projects.json"
    with patch.object(projects, "PROJECTS_FILE", missing), \
         patch.dict("os.environ", {"TRACKED_REPOS": "", "GITHUB_REPO": ""}), \
         patch.object(github_client, "_detected_repo", None), \
         patch.object(github_client.subprocess, "run", _boom):
        for u in URLS:
            assert client.get(u).status_code == 200, u
    assert not missing.exists()
