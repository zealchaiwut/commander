"""The Sprint Executive Summary issue is a report: no dashboard count may include it."""
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import server as srv  # noqa: E402
import aggregate_cache  # noqa: E402
import db  # noqa: E402
import github_client as gc  # noqa: E402
from routers import backlog_cleanup_service, sprint_summaries, status_service  # noqa: E402

REPO = "o/counted"


def _issue(n, *labels):
    return {"number": n, "title": f"t{n}", "state": "open", "updatedAt": "2026-12-24T00:00:00Z",
            "labels": [{"name": x} for x in labels]}


# sprint-1: merged, only sign-off left. sprint-2: two tickets to do. One loose ticket and one old loose summary.
ISSUES = [_issue(1, "sprint-1", "UAT"), _issue(2, "sprint-1", "docs", "sprint-summary"),
          _issue(3, "sprint-2"), _issue(4, "sprint-2"), _issue(5, "sprint-2", "docs", "sprint-summary"),
          _issue(6), _issue(7, "docs", "sprint-summary")]


@pytest.fixture(autouse=True)
def _data():
    aggregate_cache._store.clear()
    with patch.object(gc, "list_all_open_issues", lambda repo_name=None: list(ISSUES)), \
         patch.object(db, "get_mirrored_issues", lambda repo, state=None: list(ISSUES)), \
         patch.object(srv.projects_module, "load_projects", lambda: [{"repo": REPO, "name": "Counted"}]), \
         patch.object(srv, "_all_sprints_running", lambda: []), \
         patch.object(srv, "_merge_dispatch_running", lambda x: []):
        yield
    aggregate_cache._store.clear()


def test_overview_counts_only_tickets():
    home = sprint_summaries._build_home()
    assert home["stats"]["backlog"]["count"] == 3
    assert home["stats"]["awaiting_uat"]["count"] == 1
    assert home["stats"]["sprints_planned"] == {"count": 2, "total_tickets": 3}
    assert [p["backlog_count"] for p in home["projects"]] == [3]


def test_status_queue_counts_only_tickets():
    q = status_service.queue()
    assert (q["backlog"], q["uat_pending"]) == (3, 1)


def test_unassigned_backlog_skips_an_old_summary_without_sprint_label():
    assert [i["number"] for i in ISSUES if backlog_cleanup_service.is_backlog_issue(i)] == [6]
