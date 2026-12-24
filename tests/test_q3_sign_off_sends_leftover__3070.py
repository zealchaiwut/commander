"""Issue #3070: sign-off sends leftover sprint tickets to the backlog (mocked GitHub)."""
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_D = Path(__file__).parent.parent / "apps" / "dashboard"
sys.path.insert(0, str(_D))
import github_client as gc  # noqa: E402
from routers import signoff_service as so  # noqa: E402

ROOT = Path(__file__).parent.parent


def _iss(n, labels, title="T"):
    return {"number": n, "title": title, "url": f"u{n}", "state": "open",
            "labels": [{"name": l} for l in labels]}


def test_ac1_leftovers_listed_and_moved_never_closed():
    rows = [_iss(1, ["sprint-5", "UAT"]), _iss(2, ["sprint-5.1", "in-progress"]),
            _iss(3, ["sprint-6"]), _iss(4, ["sprint-5"], "Sprint 5 Executive Summary")]
    with patch.object(gc, "_mirror_issues", return_value=rows):
        listed = gc.list_open_sprint_labelled_issues("sprint-5", repo_name="o/r")
    assert {r["number"] for r in listed} == {1, 2}
    calls = []
    with patch.object(gc, "_mirror_issues", return_value=rows), \
         patch.object(gc, "update_labels", side_effect=lambda *a, **k: calls.append((a, k))), \
         patch.object(gc, "close_issue", side_effect=AssertionError("must not close")):
        moves = so.collect_backlog_moves("sprint-5", "o/r", {1}, [])
        assert [m["number"] for m in moves] == [2]
        moved, errs = so.apply_backlog_moves("o/r", moves)
    assert moved == [2] and not errs
    (a, k), = calls
    assert a[0] == 2
    assert set(k["add"]) == {"backlog", "follow-up"}
    assert "sprint-5.1" in k["remove"] and "in-progress" in k["remove"]


def test_ac2_unmerged_uat_moved_with_needs_rework():
    unmerged = [{"number": 9, "title": "x", "url": "u"}]
    with patch.object(gc, "_mirror_issues", return_value=[]):
        moves = so.collect_backlog_moves("sprint-5", "o/r", set(), unmerged)
    assert moves[0]["needs_rework"] is True
    calls = []
    with patch.object(gc, "update_labels", side_effect=lambda *a, **k: calls.append(k)):
        so.apply_backlog_moves("o/r", moves)
    assert set(calls[0]["add"]) == {"backlog", "follow-up", "needs-rework"}
    assert "needs-rework" not in calls[0]["remove"]


def test_ac3_message_counts():
    assert so.signoff_message(3, 1) == "Close 3 tickets, move 1 to backlog"
    assert so.signoff_message(1, 0) == "Close 1 ticket, move 0 to backlog"


def test_ac3_preview_and_apply_report_both_lists():
    class Srv:
        def _project_root_path(self, p): return ROOT
        def _emit_dashboard_event(self, **k): self.ev = k
    srv = Srv()
    uat = [{"number": 1, "title": "a", "url": "u1"}]
    with patch.object(so, "_server", return_value=srv), \
         patch.object(gc, "list_open_uat_issues_by_sprint_label", return_value=uat), \
         patch.object(so, "_split_unmerged", return_value=(uat, [])), \
         patch.object(gc, "_mirror_issues", return_value=[_iss(1, ["sprint-5", "UAT"]), _iss(2, ["sprint-5"])]), \
         patch.object(gc, "update_labels") as ul, \
         patch.object(gc, "approve_issue", create=True), \
         patch.object(so, "_approve_one", create=True):
        pv = so.uat_signoff_preview("o/r", "sprint-5")
        assert pv["count"] == 1 and pv["move_count"] == 1
        assert pv["move_to_backlog"][0]["number"] == 2
        ul.assert_not_called()


def test_ac6_signed_off_label_reverted_with_event():
    events, calls = [], []

    class Srv:
        def _project_root_path(self, p): return ROOT
        def _locally_signed_off_sprint_labels(self, root): return ["sprint-5"]
        def _emit_dashboard_event(self, **k): events.append(k)
    with patch.object(so, "_server", return_value=Srv()), \
         patch.object(gc, "_mirror_issues", return_value=[_iss(7, ["sprint-5"]), _iss(8, ["sprint-9"])]), \
         patch.object(gc, "update_labels", side_effect=lambda *a, **k: calls.append((a, k))):
        moved = so.reconcile_signed_off_labels("o/r")
    assert moved == [7]
    assert events[0]["type"] == "sprint_label_reverted" and events[0]["target"] == "7"
    assert "backlog" in calls[0][1]["add"]


def test_ac6_nothing_when_no_signed_off():
    class Srv:
        def _project_root_path(self, p): return ROOT
        def _locally_signed_off_sprint_labels(self, root): return []
    with patch.object(so, "_server", return_value=Srv()):
        assert so.reconcile_signed_off_labels("o/r") == []


@pytest.mark.parametrize("p", [".claude/agents/reviewer.md", "CLAUDE.md",
        ".claude/skills/commander-autopilot/SKILL.md", ".claude/skills/commander-bulk-create/SKILL.md",
        ".claude/skills/commander-status/SKILL.md", ".claude/skills/commander-usage/SKILL.md"])
def test_ac7_rule_documented(p):
    t = (ROOT / p).read_text()
    assert "follow-up" in t and "backlog" in t
