"""Issue #3080: bounded signed-off reconcile, reuse not stripped silently, move failures surfaced."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

_D = Path(__file__).parent.parent / "apps" / "dashboard"
sys.path.insert(0, str(_D))
import github_client as gc  # noqa: E402
from routers import signoff_service as so  # noqa: E402
from routers import sprint_finish as sf  # noqa: E402

ROOT = Path(__file__).parent.parent
NOW = datetime.now(timezone.utc)


def _ts(days):
    return (NOW - timedelta(days=days)).isoformat()


def _iss(n, labels, created):
    return {"number": n, "title": "T", "url": f"u{n}", "state": "open", "createdAt": created,
            "labels": [{"name": l} for l in labels]}


class Srv:
    def __init__(self, signed_days_ago, labels=("sprint-5",)):
        self.events, self.labels, self.ago = [], list(labels), signed_days_ago

    def _project_root_path(self, p): return ROOT
    def _locally_signed_off_sprint_labels(self, root): return self.labels
    def _read_plan_json(self, root, label): return {"ended_at": _ts(self.ago)}
    def _emit_dashboard_event(self, **k): self.events.append(k)


def _run(srv, rows):
    calls = []
    so._reuse_reported.clear()
    with patch.object(so, "_server", return_value=srv), \
         patch.object(gc, "_mirror_issues", return_value=rows), \
         patch.object(gc, "update_labels", side_effect=lambda *a, **k: calls.append(a[0])):
        moved = so.reconcile_signed_off_labels("o/r")
        moved2 = so.reconcile_signed_off_labels("o/r")
    return moved, moved2, calls


def test_ac1_old_signoff_outside_window_not_listed():
    srv = Srv(signed_days_ago=so.RECONCILE_WINDOW_DAYS + 5)
    with patch.object(gc, "list_open_sprint_labelled_issues", side_effect=AssertionError("must not list")):
        with patch.object(so, "_server", return_value=srv):
            assert so.reconcile_signed_off_labels("o/r") == []


def test_ac1_recent_signoff_in_window_is_reconciled():
    moved, _, calls = _run(Srv(1), [_iss(7, ["sprint-5"], _ts(3))])
    assert moved == [7] and calls[0] == 7


def test_ac2_reused_label_not_stripped_and_reported_once():
    srv = Srv(signed_days_ago=2)
    moved, moved2, calls = _run(srv, [_iss(9, ["sprint-5"], _ts(0.5))])
    assert moved == [] and moved2 == [] and calls == []
    reused = [e for e in srv.events if e["type"] == "sprint_label_reused"]
    assert len(reused) == 1 and reused[0]["target"] == "9"


def test_ac3_reconcile_failure_emits_event():
    srv = Srv(1)
    so._reuse_reported.clear()
    with patch.object(so, "_server", return_value=srv), \
         patch.object(gc, "_mirror_issues", return_value=[_iss(7, ["sprint-5"], _ts(3))]), \
         patch.object(gc, "update_labels", side_effect=RuntimeError("boom")):
        assert so.reconcile_signed_off_labels("o/r") == []
    ev = [e for e in srv.events if e["type"] == "sprint_label_revert_failed"]
    assert ev and ev[0]["detail"]["errors"][0]["number"] == 7


class FinishSrv:
    _SPRINT_LABEL_RE = __import__("re").compile(r"^sprint-[\d.]+$")

    def __init__(self):
        self.events = []
        self.github_client = type("G", (), {"close_issue": staticmethod(lambda *a, **k: None),
                                            "invalidate": staticmethod(lambda *a, **k: None)})
    def _project_root_path(self, p): return ROOT
    def _is_sprint_running(self, *a): return False
    def _sprint_branch_name(self, l): return f"sprint/{l}"
    def _branch_has_unmerged_commits(self, *a): return False
    def _open_summary_issues_for_labels(self, *a): return []
    def _bulk_complete_collect_issues(self, repo, root, label):
        return [], [_iss(11, ["sprint-5"], _ts(1)), _iss(12, ["sprint-5", "UAT"], _ts(1))]
    def _plan_json_set_state(self, *a, **k): pass
    def _sprint_db_mark_merged_completed(self, *a, **k): return True
    def _emit_dashboard_event(self, **k): self.events.append(k)


def _complete(move_side_effect):
    srv = FinishSrv()
    with patch.object(sf, "_server", return_value=srv), \
         patch.object(gc, "update_labels", side_effect=move_side_effect), \
         patch.object(sf, "invalidate_board"):
        return srv, sf.complete_sprint_step("o", "r", "sprint-5", sf.CompleteStepBody(confirmed=True))


def test_ac3_signoff_move_failure_in_response_and_event():
    def boom(*a, **k): raise RuntimeError("gh down")
    srv, resp = _complete(boom)
    assert resp["ok"] is False
    assert resp["move_errors"][0]["number"] == 11 and "gh down" in resp["move_errors"][0]["error"]
    assert resp["closed_tickets"] == [12]
    ev = [e for e in srv.events if e["type"] == "sprint_backlog_move_failed"]
    assert ev and ev[0]["detail"]["errors"][0]["number"] == 11


def test_ac3_signoff_move_success_no_errors():
    srv, resp = _complete(lambda *a, **k: None)
    assert resp["ok"] is True and resp["moved_to_backlog"] == [11] and resp["move_errors"] == []
    assert not [e for e in srv.events if e["type"] == "sprint_backlog_move_failed"]
