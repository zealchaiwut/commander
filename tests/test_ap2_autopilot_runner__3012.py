"""AC tests for #3012 autopilot runner (behavioural, no live HTTP)."""
import json
import threading
import time
from pathlib import Path

import pytest

from services.sprint_manager import autopilot_runner as ar
from services.sprint_manager.autopilot_runner import AutopilotOps


class FakeOps:
    def __init__(self, ready=True, fix_makes_ready=False, active=None, tickets=None,
                 dispatch_res=None, wait_slot=None):
        self.ready = ready
        self.fix_makes_ready = fix_makes_ready
        self.active = active
        self.tickets = tickets if tickets is not None else [1, 2]
        self.dispatch_res = dispatch_res or {"run_id": "r1", "ok": True, "failed": []}
        self.calls = []
        self._fixed = False
        self.states_seen = []
        self.rec = None
        self._ws = wait_slot

    def ops(self):
        return AutopilotOps(
            active_run=lambda: self.active,
            wait_run=lambda rid: (self.calls.append(("wait_run", rid)) or {"ok": True, "failed": []}),
            readiness=lambda s: {"ready": self.ready or self._fixed},
            preflight_fix=self._fix,
            open_tickets=lambda s: list(self.tickets),
            dispatch=lambda s, t: (self.calls.append(("dispatch", s, tuple(t))) or self.dispatch_res),
            wrap_up=lambda s: {"ok": True},
            merge=lambda s: (self.calls.append(("merge", s)) or {"ok": True}),
            wait_slot=self._ws or (lambda w, a: None),
        )

    def _fix(self, s):
        self.calls.append(("fix", s))
        self._fixed = self.fix_makes_ready
        return {"ok": True}


def _rec(projects):
    return ar.new_run_record(projects, {"max_sprints_per_queue": 10})


def run(rec, ops_by_project, tmp_path):
    return ar.execute_autopilot(rec, lambda p: ops_by_project[p].ops(), repo_root=tmp_path)


def test_states_and_parallel_queues(tmp_path):
    seen = set()
    orig = ar._QueueRunner._set

    def spy(self, sprint, state, detail=""):
        seen.add(state)
        return orig(self, sprint, state, detail)

    ar._QueueRunner._set = spy
    try:
        a, b = FakeOps(), FakeOps()
        started = {}
        barrier = threading.Barrier(2, timeout=5)
        da = a.ops()

        def disp(s, t):
            barrier.wait()  # both queues must be dispatching concurrently
            return {"run_id": "r", "ok": True, "failed": []}
        a.ops = lambda: AutopilotOps(**{**da.__dict__, "dispatch": disp})
        db = b.ops()
        b.ops = lambda: AutopilotOps(**{**db.__dict__, "dispatch": disp})
        rec = _rec([{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]},
                    {"project": "o/b", "sprints": ["sprint-3", "sprint-4"]}])
        run(rec, {"o/a": a, "o/b": b}, tmp_path)
    finally:
        ar._QueueRunner._set = orig
    assert {"readiness", "running", "wrap_up", "merging", "done"} <= seen
    for q in rec["queues"]:
        assert [s["state"] for s in q["sprints"]] == ["done", "done"]
        assert q["state"] == "done"


def test_joins_running_sprint_as_first_no_dispatch(tmp_path):
    f = FakeOps(active={"run_id": "live1", "sprint_label": "sprint-9"})
    rec = _rec([{"project": "o/a", "sprints": ["sprint-1"]}])
    run(rec, {"o/a": f}, tmp_path)
    sprints = rec["queues"][0]["sprints"]
    assert sprints[0]["label"] == "sprint-9" and sprints[0]["attached"]
    assert ("wait_run", "live1") in f.calls
    assert not any(c[0] == "dispatch" and c[1] == "sprint-9" for c in f.calls)
    assert sprints[0]["state"] == "done"
    assert [s["label"] for s in sprints] == ["sprint-9", "sprint-1"]


def test_readiness_fix_once_then_ok(tmp_path):
    f = FakeOps(ready=False, fix_makes_ready=True)
    rec = _rec([{"project": "o/a", "sprints": ["sprint-1"]}])
    run(rec, {"o/a": f}, tmp_path)
    assert [c for c in f.calls if c[0] == "fix"] == [("fix", "sprint-1")]
    assert rec["queues"][0]["sprints"][0]["state"] == "done"


def test_not_ready_stops_only_that_queue(tmp_path):
    bad, good = FakeOps(ready=False), FakeOps()
    rec = _rec([{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]},
                {"project": "o/b", "sprints": ["sprint-3"]}])
    run(rec, {"o/a": bad, "o/b": good}, tmp_path)
    qa, qb = rec["queues"]
    assert qa["stop_reason"] == "not_ready"
    assert len([c for c in bad.calls if c[0] == "fix"]) == 1
    assert [s["state"] for s in qa["sprints"]] == ["parked", "skipped"]
    assert qb["stop_reason"] is None and qb["sprints"][0]["state"] == "done"


def test_continue_past_failure_dispatch_and_parked(tmp_path):
    f = FakeOps(dispatch_res={"run_id": "r", "ok": False, "failed": [2]})
    rec = _rec([{"project": "o/a", "sprints": ["sprint-1"]}])
    run(rec, {"o/a": f}, tmp_path)
    s = rec["queues"][0]["sprints"][0]
    assert s["state"] == "parked" and s["failed"] == [2]
    assert ("dispatch", "sprint-1", (1, 2)) in f.calls


def test_waiting_slot_state_visible(tmp_path):
    observed = []
    rec = _rec([{"project": "o/a", "sprints": ["sprint-1"]}])

    def ws(on_wait, on_acq):
        on_wait()
        observed.append(json.loads(ar.autopilot_path(rec["autopilot_id"], tmp_path).read_text())
                        ["queues"][0]["state"])
        on_acq()
    f = FakeOps(wait_slot=ws)
    run(rec, {"o/a": f}, tmp_path)
    assert observed == ["waiting_slot"]
    assert rec["queues"][0]["state"] == "done"


def test_default_wait_slot_uses_llm_slots(monkeypatch):
    from services.sprint_manager import llm_slots
    used = []
    from contextlib import contextmanager

    @contextmanager
    def gate(*a, **k):
        used.append(a)
        yield
    monkeypatch.setattr(llm_slots, "gate", gate)
    ar.default_wait_slot(lambda: None, lambda: None)
    assert used


def test_state_persisted_each_transition(tmp_path):
    rec = _rec([{"project": "o/a", "sprints": ["sprint-1"]}])
    snaps = []
    orig = ar.save_run

    def spy(r, root):
        orig(r, root)
        snaps.append(json.loads(ar.autopilot_path(r["autopilot_id"], root).read_text())
                     ["queues"][0]["sprints"][0]["state"])
    ar.save_run = spy
    try:
        run(rec, {"o/a": FakeOps()}, tmp_path)
    finally:
        ar.save_run = orig
    for st in ("readiness", "running", "wrap_up", "merging", "done"):
        assert st in snaps
    assert ar.load_run(rec["autopilot_id"], tmp_path)["status"] == "done"


def test_resume_interrupted_reattaches_without_duplicate_dispatch(tmp_path):
    rec = _rec([{"project": "o/a", "sprints": ["sprint-1"]}])
    s = rec["queues"][0]["sprints"][0]
    s.update(state="running", run_id="live1", attached=True)
    rec["queues"][0]["state"] = "running"
    ar.save_run(rec, tmp_path)
    f = FakeOps(active={"run_id": "live1", "sprint_label": "sprint-1"})
    ids = ar.resume_interrupted(lambda p: f.ops(), repo_root=tmp_path, background=False)
    assert ids == [rec["autopilot_id"]]
    assert not any(c[0] == "dispatch" for c in f.calls)
    out = ar.load_run(rec["autopilot_id"], tmp_path)
    assert out["status"] == "done" and out["queues"][0]["sprints"][0]["state"] == "done"


def test_resume_redispatches_remaining_tickets_only(tmp_path):
    rec = _rec([{"project": "o/a", "sprints": ["sprint-1"]}])
    rec["queues"][0]["sprints"][0]["state"] = "running"
    ar.save_run(rec, tmp_path)
    f = FakeOps(tickets=[5])  # only the remaining open ticket
    ar.resume_interrupted(lambda p: f.ops(), repo_root=tmp_path, background=False)
    assert [c for c in f.calls if c[0] == "dispatch"] == [("dispatch", "sprint-1", (5,))]


def test_resume_skips_finished_and_stopped(tmp_path):
    rec = _rec([{"project": "o/a", "sprints": ["sprint-1"]}])
    rec["status"] = "done"
    ar.save_run(rec, tmp_path)
    assert ar.resume_interrupted(lambda p: FakeOps().ops(), repo_root=tmp_path,
                                 background=False) == []


def test_off_by_default_no_schedule(tmp_path):
    rec = _rec([{"project": "o/a", "sprints": ["sprint-1"]}])
    assert not any("schedule" in k or "cron" in k for k in rec)
    assert list((tmp_path).rglob("autopilot-*.json")) == []  # nothing until started
    assert ar.resume_interrupted(lambda p: FakeOps().ops(), repo_root=tmp_path) == []
