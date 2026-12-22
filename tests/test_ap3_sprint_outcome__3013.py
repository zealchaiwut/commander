"""AC tests for #3013 sprint outcome / stop rules / merge / sign-off (no live HTTP)."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from services.sprint_manager import autopilot_runner as ar
from services.sprint_manager.autopilot_runner import AutopilotOps


class Ops:
    def __init__(self, merged=None, merge_ok=True, failed=None, usage=None):
        self.merged = merged if merged is not None else {}
        self.merge_ok = merge_ok
        self.failed = failed or []
        self.usage = usage
        self.calls = []

    def ops(self):
        return AutopilotOps(
            active_run=lambda: None,
            wait_run=lambda r: {"ok": True, "failed": []},
            readiness=lambda s: {"ready": True},
            preflight_fix=lambda s: {"ok": True},
            open_tickets=lambda s: [1, 2],
            dispatch=lambda s, t: (self.calls.append(("dispatch", s)) or
                                   {"run_id": "r", "ok": not self.failed, "failed": list(self.failed)}),
            wrap_up=lambda s: {"ok": True},
            merge=lambda s: (self.calls.append(("merge", s)) or {"ok": self.merge_ok}),
            merged_tickets=lambda s: self.merged.get(s, [1]),
            usage_pct=(lambda: self.usage()) if callable(self.usage) else None,
            mark_pending_signoff=lambda s: self.calls.append(("signoff", s)),
        )


def run(rec, by, tmp_path, **kw):
    return ar.execute_autopilot(rec, lambda p: by[p].ops(), repo_root=tmp_path, **kw)


def rec_for(projects, **policy):
    return ar.new_run_record(projects, {"max_sprints_per_queue": 10, **policy})


def test_success_merges_and_next_sprint_starts(tmp_path):
    o = Ops()
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]}])
    run(rec, {"o/a": o}, tmp_path)
    q = rec["queues"][0]
    assert [s["state"] for s in q["sprints"]] == ["done", "done"]
    assert ("merge", "sprint-1") in o.calls and ("merge", "sprint-2") in o.calls
    assert o.calls.index(("merge", "sprint-1")) < o.calls.index(("dispatch", "sprint-2"))


def test_nothing_merged_stops_queue_other_project_continues(tmp_path):
    a = Ops(merged={"sprint-2": []})
    b = Ops()
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1", "sprint-2", "sprint-3"]},
                   {"project": "o/b", "sprints": ["sprint-9"]}])
    run(rec, {"o/a": a, "o/b": b}, tmp_path)
    qa, qb = rec["queues"]
    assert [s["state"] for s in qa["sprints"]] == ["done", "failed", "skipped"]
    assert qa["stop_reason"] == "nothing_merged"
    assert ("dispatch", "sprint-3") not in a.calls
    assert ("merge", "sprint-2") not in a.calls
    assert qb["stop_reason"] is None and qb["sprints"][0]["state"] == "done"


def test_develop_merge_failure_stops_queue(tmp_path):
    o = Ops(merge_ok=False)
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]}])
    run(rec, {"o/a": o}, tmp_path)
    q = rec["queues"][0]
    assert q["stop_reason"] == "merge_failed"
    assert q["sprints"][0]["state"] == "failed" and q["sprints"][1]["state"] == "skipped"
    assert ("signoff", "sprint-1") not in o.calls


def test_not_ready_stops_queue(tmp_path):
    o = Ops()
    d = o.ops()
    ops = AutopilotOps(**{**d.__dict__, "readiness": lambda s: {"ready": False}})
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]}])
    ar.execute_autopilot(rec, lambda p: ops, repo_root=tmp_path)
    assert rec["queues"][0]["stop_reason"] == "not_ready"


def test_parked_tickets_do_not_fail_sprint_when_something_merged(tmp_path):
    o = Ops(failed=[2], merged={"sprint-1": [1]})
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1"]}])
    run(rec, {"o/a": o}, tmp_path)
    s = rec["queues"][0]["sprints"][0]
    assert s["state"] == "done" and s["failed"] == [2]
    assert ("merge", "sprint-1") in o.calls


def test_merged_sprint_recorded_for_signoff_only(tmp_path):
    o = Ops(merged={"sprint-2": []})
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]}])
    run(rec, {"o/a": o}, tmp_path)
    assert [c for c in o.calls if c[0] == "signoff"] == [("signoff", "sprint-1")]


def test_stop_at_lets_no_new_step_start(tmp_path):
    o = Ops()
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]}])
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    rec["stop_at"] = past.isoformat()
    run(rec, {"o/a": o}, tmp_path)
    assert rec["queues"][0]["stop_reason"] == "stop_at"
    assert not o.calls


def test_stop_at_finishes_current_step(tmp_path):
    o = Ops()
    t = [datetime(2030, 1, 1, tzinfo=timezone.utc)]
    base = o.ops()

    def dispatch(s, tk):
        t[0] += timedelta(hours=5)  # stop_at passes mid-sprint
        return base.dispatch(s, tk)
    ops = AutopilotOps(**{**base.__dict__, "dispatch": dispatch})
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]}])
    rec["stop_at"] = (t[0] + timedelta(hours=1)).isoformat()
    ar.execute_autopilot(rec, lambda p: ops, repo_root=tmp_path, now_fn=lambda: t[0])
    sp = rec["queues"][0]["sprints"]
    assert sp[0]["state"] == "done" and sp[1]["state"] == "skipped"
    assert rec["queues"][0]["stop_reason"] == "stop_at"


def test_usage_pause_is_resumable(tmp_path):
    level = {"v": 95.0}
    o = Ops(usage=lambda: level["v"])
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]}], usage_pause_pct=90)
    run(rec, {"o/a": o}, tmp_path)
    assert rec["status"] == "paused" and rec["queues"][0]["state"] == "paused"
    assert not o.calls
    level["v"] = 10.0
    out = ar.resume_paused(rec["autopilot_id"], lambda p: o.ops(), repo_root=tmp_path, background=False)
    assert out["status"] == "done"
    assert [s["state"] for s in out["queues"][0]["sprints"]] == ["done", "done"]


def test_operator_stop(tmp_path):
    o = Ops()
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1"]}])
    ar.save_run(rec, tmp_path)
    ar.request_stop(rec["autopilot_id"], tmp_path)
    run(rec, {"o/a": o}, tmp_path)
    assert rec["queues"][0]["stop_reason"] == "stopped" and not o.calls
    assert rec["status"] == "stopped"


def test_max_sprints_per_queue(tmp_path):
    o = Ops()
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1", "sprint-2", "sprint-3"]}],
                  max_sprints_per_queue=2)
    rec["policy"]["max_sprints_per_queue"] = 2
    run(rec, {"o/a": o}, tmp_path)
    q = rec["queues"][0]
    assert q["stop_reason"] == "max_sprints"
    assert [s["state"] for s in q["sprints"]] == ["done", "done", "skipped"]


def test_pending_signoff_listed_via_api_and_never_master_prd(tmp_path, monkeypatch):
    """mark_pending_signoff feeds GET /api/sprints/pending-signoff; merge is uat_signoff=False."""
    import project_resolver
    from routers import autopilot as ap
    from routers import sprints as sprints_router
    from routers import sprints_service

    proj = tmp_path / "proj"
    (proj / ".commander" / "sprints").mkdir(parents=True)
    monkeypatch.setattr(project_resolver, "resolve_project_path", lambda p: str(proj))
    monkeypatch.setattr(project_resolver, "resolve_project_repo", lambda p: "o/a")

    captured = {}

    async def fake_complete(sprint, body):
        captured["sprint"], captured["body"] = sprint, body
        return {"ok": True}
    monkeypatch.setattr(sprints_router, "complete_after_dispatch_endpoint", fake_complete)

    ops = ap.build_ops("o/a")
    assert ops.merge("sprint-7") == {"ok": True}
    assert captured["body"].uat_signoff is False
    ops.mark_pending_signoff("sprint-7")

    class Srv:
        @staticmethod
        def _project_root_path(p):
            return proj

        @staticmethod
        def _commander_dir(root):
            return Path(root) / ".commander"
    monkeypatch.setattr(sprints_service, "_server", lambda: Srv)
    assert sprints_service.pending_signoff_sprints("o/a") == {"labels": ["sprint-7"]}


def test_no_master_or_prd_endpoint_called(tmp_path):
    """Whole run through the runner: only develop-merge op is used; no master/prd calls."""
    o = Ops()
    seen = []
    base = o.ops()
    ops = AutopilotOps(**{**base.__dict__, "merge": lambda s: (seen.append(s) or {"ok": True})})
    rec = rec_for([{"project": "o/a", "sprints": ["sprint-1"]}])
    ar.execute_autopilot(rec, lambda p: ops, repo_root=tmp_path)
    assert seen == ["sprint-1"]
    # the AutopilotOps surface has no master/prd/uat-deploy operation at all
    assert not [f for f in AutopilotOps.__dataclass_fields__ if any(k in f for k in ("master", "prd", "deploy", "uat"))]
