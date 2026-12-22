"""Issue #3050: a running sprint must not look finished because its summary issue exists."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT / "apps" / "dashboard", _ROOT / "services" / "sprint_manager"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from routers import sprint_nav  # noqa: E402

SUMMARY = {"number": 99, "title": "Sprint 5 Executive Summary"}


def _call(summaries, active_runs):
    issues = {5: [{"number": 1, "column": "in-progress", "labels": []},
                  {"number": 2, "column": "backlog", "labels": []}]}
    srv = MagicMock()
    srv._finished_sprint_summaries.return_value = summaries
    gc = MagicMock()
    gc.list_sprints.return_value = [5]
    gc.group_issues_by_sprint.return_value = issues
    gc.get_repo_for_operation.return_value = "o/r"
    with patch.object(sprint_nav, "_server", return_value=srv), \
         patch.object(sprint_nav, "github_client", gc), \
         patch("services.sprint_manager.dispatch_runner.list_dispatch_runs",
               return_value=active_runs, create=True) as lr, \
         patch("dispatch_runner.list_dispatch_runs", return_value=active_runs, create=True), \
         patch("routers.sprints._commander_repo_root", return_value=Path("/tmp/x"), create=True):
        return sprint_nav.get_sprint_nav_status(repo="o/r")


def test_ac1_active_run_with_summary_is_running():
    r = _call({"sprint-5": SUMMARY}, [{"sprint_label": "sprint-5", "status": "running"}])
    assert r["sprint"] == 5
    assert r["state"] == "running"
    assert r["summary_issue"] is None


def test_ac2_finished_decided_by_run_state_not_issue_existence():
    # Same summary, differing only in whether a run is active.
    running = _call({"sprint-5": SUMMARY}, [{"sprint_label": "sprint-5"}])
    idle = _call({"sprint-5": SUMMARY}, [])
    assert running["state"] == "running"
    assert idle["state"] == "finished"


def test_ac3_really_finished_sprint_still_finished():
    r = _call({"sprint-5": SUMMARY}, [{"sprint_label": "sprint-6"}])  # run for other sprint
    assert r["state"] == "finished"
    assert r["summary_issue"] == SUMMARY


def test_no_summary_no_run_is_running():
    assert _call({}, [])["state"] == "running"
