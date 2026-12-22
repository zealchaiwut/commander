"""AC tests for #3041 autopilot sprint branch (in-process, no live HTTP/gh)."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from routers import autopilot as api  # noqa: E402
from services.sprint_manager import autopilot_runner as ar  # noqa: E402

REPO = "o/a"


@pytest.fixture
def ops(tmp_path):
    with patch("project_resolver.resolve_project_repo", return_value=REPO), \
         patch("project_resolver.resolve_project_path", return_value=tmp_path), \
         patch.object(api, "_repo_root", return_value=tmp_path), \
         patch("services.sprint_manager.dispatch_runner.load_project_config", return_value={}), \
         patch("services.sprint_manager.dispatch_runner.load_run", return_value={}):
        yield tmp_path


def _sprint(rec):
    q = rec["queues"][0]
    return q["sprints"][0] if isinstance(q["sprints"], list) else list(q["sprints"].values())[0]


def _run_obj():
    return SimpleNamespace(dispatch_run_ids=["r1"], last_failed_issue=None, status="done")


def test_ac1_sprint_branch_created_and_passed_to_start_overnight(ops):
    with patch("services.sprint_manager.sprint_branch.ensure_sprint_branch",
               return_value="sprint/sprint-5") as ens, \
         patch("services.sprint_manager.overnight_runner.start_overnight",
               return_value=_run_obj()) as so:
        o = api.build_ops("o/a")
        res = o.dispatch("sprint-5", [1, 2])
    assert ens.call_args.args[:2] == ("sprint-5", REPO)
    assert so.call_args.kwargs["sprint_branch"] == "sprint/sprint-5"
    assert res["ok"] is True


def test_ac2_no_branch_raises_and_nothing_dispatched(ops):
    for kw in ({"return_value": None}, {"side_effect": RuntimeError("git boom")}):
        with patch("services.sprint_manager.sprint_branch.ensure_sprint_branch", **kw), \
             patch("services.sprint_manager.overnight_runner.start_overnight") as so:
            o = api.build_ops("o/a")
            with pytest.raises(RuntimeError, match="sprint branch unavailable"):
                o.dispatch("sprint-5", [1])
        so.assert_not_called()


def test_ac2_runner_fails_sprint_with_reason(tmp_path):
    calls = []

    def dispatch(s, t):
        raise RuntimeError("sprint branch unavailable for sprint-1: boom")

    ops = ar.AutopilotOps(
        active_run=lambda: None, wait_run=lambda r: {"ok": True, "failed": []},
        readiness=lambda s: {"ready": True}, preflight_fix=lambda s: {"ok": True},
        open_tickets=lambda s: [1], dispatch=dispatch,
        wrap_up=lambda s: calls.append("wrap") or {"ok": True},
        merge=lambda s: calls.append("merge") or {"ok": True},
        wait_slot=lambda w, a: None,
        merged_tickets=lambda s: [],
    )
    rec = ar.new_run_record([{"project": "o/a", "sprints": ["sprint-1"]}],
                            {"max_sprints_per_queue": 10})
    out = ar.execute_autopilot(rec, lambda p: ops, repo_root=tmp_path)
    sp = _sprint(rec)
    assert sp["state"] == "failed"
    assert "sprint branch unavailable" in sp["detail"]
    assert calls == []


def _wrap(_ops, runs):
    with patch("services.sprint_manager.dispatch_runner.list_dispatch_runs", return_value=runs):
        o = api.build_ops("o/a")
        return o.wrap_up("sprint-5")


def test_ac3_wrap_up_not_ok_without_branch_or_pr(ops):
    assert _wrap(ops, [])["ok"] is False
    assert _wrap(ops, [{"sprint_branch": None, "sprint_pr_number": None}])["ok"] is False
    r = _wrap(ops, [{"sprint_branch": "sprint/sprint-5", "sprint_pr_number": None,
                     "sprint_pr_error": "gate failed"}])
    assert r["ok"] is False and r["reason"] == "gate failed"


def test_ac3_wrap_up_ok_with_sprint_pr(ops):
    assert _wrap(ops, [{"sprint_branch": "sprint/sprint-5", "sprint_pr_number": 9}])["ok"] is True


def test_ac3_runner_surfaces_wrap_up_reason(tmp_path):
    ops = ar.AutopilotOps(
        active_run=lambda: None, wait_run=lambda r: {"ok": True, "failed": []},
        readiness=lambda s: {"ready": True}, preflight_fix=lambda s: {"ok": True},
        open_tickets=lambda s: [1],
        dispatch=lambda s, t: {"run_id": "r", "ok": True, "failed": []},
        wrap_up=lambda s: {"ok": False, "reason": "no PR"},
        merge=lambda s: pytest.fail("must not merge"),
        wait_slot=lambda w, a: None, merged_tickets=lambda s: [1],
    )
    rec = ar.new_run_record([{"project": "o/a", "sprints": ["sprint-1"]}],
                            {"max_sprints_per_queue": 10})
    ar.execute_autopilot(rec, lambda p: ops, repo_root=tmp_path)
    sp = _sprint(rec)
    assert sp["state"] == "failed" and sp["detail"] == "no PR"
