"""Behavioural AC tests for issue #2881 (Resync from GitHub). No live HTTP/GitHub."""
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))

from routers import sprint_live  # noqa: E402
from routers import mirror_staleness  # noqa: E402

REPO = "zealchaiwut/commander"
H = {"X-Commander-Client": "dashboard"}


class FakeMirror:
    def __init__(self):
        self.issues = [
            {"number": 1, "state": "open", "title": "a", "labels": [{"name": "x"}]},
            {"number": 2, "state": "open", "title": "b", "labels": []},
            {"number": 3, "state": "open", "title": "c", "labels": []},
        ]
        self.calls = 0

    def sync(self, repo):
        self.calls += 1
        self.issues = [
            {"number": 1, "state": "open", "title": "a2", "labels": [{"name": "x"}]},  # changed
            {"number": 3, "state": "open", "title": "c", "labels": []},                 # same
            {"number": 4, "state": "open", "title": "d", "labels": []},                 # added
        ]                                                                               # 2 removed
        return {"status": 200}


@pytest.fixture
def env():
    sprint_live._resync_last.clear()
    fm = FakeMirror()
    app = FastAPI()
    app.include_router(sprint_live.router)
    projects = [{"repo": REPO, "name": "commander"}]
    with patch("projects.load_projects", return_value=projects), \
         patch.object(sprint_live.db, "get_mirrored_issues", side_effect=lambda r, *a, **k: list(fm.issues)), \
         patch.object(sprint_live.db, "get_sync_updated_at", return_value="2026-01-01T00:00:00+00:00"), \
         patch.object(sprint_live.db, "get_sync_etag", return_value=None), \
         patch.object(sprint_live.github_events_sync, "sync_issues_mirror", side_effect=fm.sync), \
         patch.object(sprint_live.github_events_sync, "reconcile_closed_issues", return_value={}), \
         patch("github_milestones.sync_milestones_mirror", return_value={}):
        yield TestClient(app), fm
    sprint_live._resync_last.clear()


def test_resync_counts_changes(env):
    c, fm = env
    r = c.post(f"/api/mirror/resync?project={REPO}", headers=H)
    assert r.status_code == 200, r.text
    b = r.json()
    assert (b["added"], b["changed"], b["removed"]) == (1, 1, 1)
    assert b["last_synced_at"] == "2026-01-01T00:00:00+00:00"
    assert fm.calls == 1


def test_two_quick_presses_run_one_sync(env):
    c, fm = env
    assert c.post(f"/api/mirror/resync?project={REPO}", headers=H).status_code == 200
    r = c.post(f"/api/mirror/resync?project={REPO}", headers=H)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1
    assert fm.calls == 1


def test_unknown_project_404(env):
    c, fm = env
    assert c.post("/api/mirror/resync?project=nobody/nothing", headers=H).status_code == 404
    assert fm.calls == 0


def test_requires_client_header(env):
    c, fm = env
    assert c.post(f"/api/mirror/resync?project={REPO}").status_code == 400
    assert fm.calls == 0


def test_failure_returns_502_and_allows_retry(env):
    c, fm = env
    with patch.object(sprint_live.github_events_sync, "sync_issues_mirror", return_value={"error": "boom"}):
        r = c.post(f"/api/mirror/resync?project={REPO}", headers=H)
    assert r.status_code == 502 and "boom" in r.json()["detail"]
    assert c.post(f"/api/mirror/resync?project={REPO}", headers=H).status_code == 200


def test_last_synced_at_helper():
    with patch("db.get_sync_updated_at", return_value="2026-02-02T00:00:00+00:00") as m:
        assert mirror_staleness.last_synced_at(REPO) == "2026-02-02T00:00:00+00:00"
        m.assert_called_with(f"issues:{REPO}")
    with patch("db.get_sync_updated_at", side_effect=RuntimeError):
        assert mirror_staleness.last_synced_at(REPO) is None
