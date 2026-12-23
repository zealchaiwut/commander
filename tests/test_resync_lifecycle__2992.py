"""Issue #2992 — resync + nightly job complete finished sprints."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402
import github_client  # noqa: E402
import startup  # noqa: E402
from routers import sprint_lifecycle_sweep as sweep  # noqa: E402
from routers import board_service  # noqa: E402

REPO = "zealchaiwut/commander"
NOW = datetime(2026, 12, 21, tzinfo=timezone.utc)
RECENT = (NOW - timedelta(days=1)).isoformat()
OLD = (NOW - timedelta(days=30)).isoformat()


def _seed(label, state="ready_to_merge", ended=RECENT, parent=None):
    db.transition_sprint_state(label, "running", actor="manager", project=REPO,
                               started_at=OLD, parent_label=parent)
    db.transition_sprint_state(label, state, actor="manager", project=REPO, ended_at=ended)


def _state(label):
    return db.canonical_lifecycle((db.get_sprint(label, project=REPO) or {}).get("state"))


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    yield


def _run(open_labels=(), merged=(), unmerged=None, **kw):
    with patch.object(sweep, "_open_sprint_labels", lambda r: set(open_labels)):
        return sweep.sweep_project(REPO, now=NOW, merged_branches=lambda r: set(merged),
                                   has_unmerged=lambda r, l: unmerged, **kw)


def test_ac1_branch_merged_completes():
    _seed("sprint-1")
    assert _run(merged={"sprint/sprint-1"}) == ["sprint-1"]
    assert _state("sprint-1") == "completed"


def test_ac1_no_unmerged_commits_completes():
    _seed("sprint-2")
    assert _run(unmerged=False) == ["sprint-2"]
    assert _state("sprint-2") == "completed"


def test_ac1_ended_over_7_days_completes():
    _seed("sprint-3", ended=OLD)
    assert _run(unmerged=True) == ["sprint-3"]
    assert _state("sprint-3") == "completed"


def test_ac1_open_ticket_keeps_open():
    _seed("sprint-4", ended=OLD)
    assert _run(open_labels={"sprint-4"}, merged={"sprint/sprint-4"}, unmerged=False) == []
    assert _state("sprint-4") != "completed"


def test_ac1_recent_unmerged_stays_open():
    _seed("sprint-5")
    assert _run(unmerged=True) == []
    assert _state("sprint-5") != "completed"


def test_ac1_resync_endpoint_runs_pass():
    from fastapi.testclient import TestClient
    import server as srv
    from routers import sprint_live
    _seed("sprint-6", ended=OLD)
    with patch.object(sweep, "_merged_branches", lambda r: set()), \
         patch.object(sweep, "_git_has_unmerged", lambda r, l: True), \
         patch.object(sweep, "_open_sprint_labels", lambda r: set()), \
         patch("projects.load_projects", return_value=[{"repo": REPO}]), \
         patch("project_resolver.resolve_project_repo", return_value=REPO), \
         patch.object(sprint_live.github_events_sync, "sync_issues_mirror", return_value={"status": 304}), \
         patch.object(sprint_live.github_events_sync, "reconcile_closed_issues", return_value={}), \
         patch("github_milestones.sync_milestones_mirror", return_value={}), \
         patch.object(sprint_live, "_resync_last", {}):
        client = TestClient(srv.app)
        r = client.post("/api/mirror/resync", params={"project": REPO},
                        headers={"X-Commander-Client": "test"})
    assert r.status_code == 200, r.text
    assert "sprint-6" in r.json()["lifecycle_completed"]
    assert _state("sprint-6") == "completed"


def test_ac2_nightly_job_function_runs_pass():
    _seed("sprint-7", ended=OLD)
    with patch.object(sweep, "_merged_branches", lambda r: set()), \
         patch.object(sweep, "_git_has_unmerged", lambda r, l: True), \
         patch.object(sweep, "_open_sprint_labels", lambda r: set()), \
         patch("projects.load_projects", return_value=[{"repo": REPO}]):
        res = startup.run_lifecycle_sweep_once()
    assert res[REPO] == ["sprint-7"]
    assert _state("sprint-7") == "completed"


def test_ac2_nightly_loop_registered_at_startup():
    import server as srv
    assert asyncio.iscoroutinefunction(startup._lifecycle_sweep_loop)
    assert srv._lifecycle_sweep_loop is startup._lifecycle_sweep_loop


def _issue(n, label):
    return {"number": n, "title": f"T{n}", "state": "open", "labels": [{"name": label}], "body": ""}


def test_ac3_lineage_only_chains_with_open_tickets():
    _seed("sprint-10", state="needs_rework")
    _seed("sprint-10.1", state="needs_rework", parent="sprint-10")
    _seed("sprint-20", state="needs_rework")
    _seed("sprint-20.1", state="needs_rework", parent="sprint-20")
    issues = [_issue(1, "sprint-20.1")]
    with patch.object(github_client, "cached_open_issues_with_body", lambda p: issues):
        board = board_service.assemble_board(REPO)
    chains = [c.get("chain") for c in board["sections"]["lineage"]]
    assert ["sprint-20", "sprint-20.1"] in chains
    assert ["sprint-10", "sprint-10.1"] not in chains


FIXTURE = ["sprint-1022", "sprint-1022.1", "sprint-1022.2", "sprint-1022.3", "sprint-1022.4",
           "sprint-1024", "sprint-1024.1", "sprint-1024.2"]


def test_ac4_one_shot_completes_fixture_and_clears_board():
    for l in FIXTURE:
        base = l.split(".")[0]
        _seed(l, state="needs_rework", ended=OLD, parent=base if l != base else None)
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "lifecycle_sweep_cli", Path(__file__).resolve().parent.parent / "scripts" / "lifecycle_sweep.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    with patch.object(sweep, "_merged_branches", lambda r: set()), \
         patch.object(sweep, "_git_has_unmerged", lambda r, l: True), \
         patch.object(sweep, "_open_sprint_labels", lambda r: set()), \
         patch.object(sys, "argv", ["lifecycle_sweep.py", "--repo", REPO, "--yes"]):
        assert cli.main() == 0
    assert all(_state(l) == "completed" for l in FIXTURE)
    with patch.object(github_client, "cached_open_issues_with_body", lambda p: []):
        board = board_service.assemble_board(REPO)
    shown = set()
    for sec in ("running", "needs_rework", "ready_to_merge", "draft", "lineage"):
        for c in board["sections"][sec]:
            shown.add(c.get("label") or c.get("sprint") or "")
            shown.update(c.get("chain") or [])
    assert not (shown & set(FIXTURE))


def test_ac4_dry_run_writes_nothing():
    _seed("sprint-30", ended=OLD)
    assert _run(unmerged=True, dry_run=True) == ["sprint-30"]
    assert _state("sprint-30") != "completed"


def test_ac5_never_writes_to_github():
    import subprocess
    _seed("sprint-40", ended=OLD)
    with patch.object(subprocess, "run", side_effect=AssertionError("subprocess")), \
         patch.object(subprocess, "Popen", side_effect=AssertionError("subprocess")):
        assert _run(unmerged=True) == ["sprint-40"]
