"""Hotfix: a live run must stay on the board and the Run tab.

The "Sprint N Executive Summary" issue is posted when a run starts, and the board
treated it as "finished", so a running sprint vanished from every section.
"""
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import github_client  # noqa: E402
from routers import board_service  # noqa: E402
from services.sprint_manager import sprint_state  # noqa: E402

REPO = "owner/repo"
LIVE = [{"project": REPO, "sprint_label": "sprint-190", "pid": None,
         "source": "dispatch", "run_id": "r1", "started_at": "2026-12-23T00:00:00+00:00"}]


def _issue(number, title, *labels):
    return {"number": number, "title": title, "state": "open",
            "labels": [{"name": n} for n in labels]}


def _board(issues):
    with patch.object(github_client, "cached_open_issues_with_body", return_value=issues), \
         patch.object(github_client, "peek_merged_sprint_branches", return_value=set()), \
         patch.object(sprint_state, "running_sprints", return_value=LIVE), \
         patch.object(board_service.db, "list_sprints_lifecycle", return_value=[]):
        return board_service.assemble_board(REPO)


@pytest.mark.parametrize("issues", [
    [],
    [_issue(1, "Sprint 190 Executive Summary", "sprint-190", "sprint-summary", "docs")],
    [_issue(1, "Sprint 190 Executive Summary", "sprint-190", "sprint-summary", "docs"),
     _issue(2, "work", "sprint-190")],
], ids=["empty-cache", "summary-only", "summary-and-tickets"])
def test_live_run_is_always_in_running(issues):
    running = _board(issues)["sections"]["running"]
    assert [c["label"] for c in running] == ["sprint-190"]
    assert all("Executive Summary" not in t["title"] for t in running[0]["tickets"])


def test_mirror_is_used_even_when_rows_lack_body():
    mirror = [_issue(5, "no body", "sprint-190")]
    with patch.object(github_client, "_mirror_issues", return_value=mirror):
        assert github_client.cached_open_issues_with_body(REPO) == mirror


def test_created_issue_is_written_to_the_mirror():
    with patch.object(github_client, "_run", return_value="https://github.com/owner/repo/issues/7"), \
         patch.object(github_client, "_mirror_issues", return_value=[_issue(1, "x")]), \
         patch("db.upsert_issues") as upsert:
        github_client.create_issue("t", "b", ["sprint-3"], repo_name=REPO)
    row = upsert.call_args.args[1][0]
    assert (row["number"], row["labels"]) == (7, [{"name": "sprint-3"}])


def test_idle_endpoint_does_not_report_a_live_run_as_last_run():
    from routers import sprints

    with patch.object(sprint_state, "running_sprints", return_value=LIVE), \
         patch("project_resolver.resolve_project_repo", return_value=REPO):
        body = sprints.get_run_idle(REPO)
    assert body["running"] is True
    assert body["last_run"] is None
    assert body["sprint_label"] == "sprint-190"


def test_sprint_ticket_gets_one_sprint_label_and_no_backlog():
    import server

    assert server._compose_ticket_labels("sprint-4", ["backlog", "sprint-2", "ui"]) == ["sprint-4", "ui"]
    assert server._compose_ticket_labels("", ["backlog", "ui"]) == ["backlog", "ui"]
