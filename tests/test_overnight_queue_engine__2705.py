"""Behavioural tests for the overnight queue engine (#2705). Fake boundaries, no HTTP."""
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from services.sprint_manager import overnight_queue as oq


class Fake:
    def __init__(self, fail=None, merged=1, boom_on=None):
        self.calls = []
        self.events = []
        self.labels = []
        self.signoffs = []
        self.fail = fail or {}      # ticket -> True means always fails
        self.merged = merged
        self.boom_on = boom_on
        self.children = 0

    def ops(self):
        return oq.QueueOps(
            preflight_fix=self.preflight, babysit=self.babysit,
            create_child=self.create_child, complete=self.complete,
            label_needs_human=self.labels.append, emit=self.events.append)

    def preflight(self, sprint):
        self.calls.append(("preflight_fix", sprint)); return {"ok": True}

    def babysit(self, sprint, tickets=None):
        self.calls.append(("babysitter", sprint))
        if self.boom_on == sprint:
            self.boom_on = None
            raise RuntimeError("crash")
        ts = tickets if tickets is not None else [int(sprint[-1]) * 10]
        return {"tickets": ts, "failed": [t for t in ts if self.fail.get(t)]}

    def create_child(self, parent, tickets):
        self.children += 1
        c = f"{parent}.{self.children}"
        self.calls.append(("create_child", c)); return c

    def complete(self, sprint, uat):
        self.calls.append(("complete", sprint)); self.signoffs.append(uat)
        return {"ok": True, "merged": self.merged}


def mk(tmp_path, fake, sprints=("s1", "s2", "s3"), project="o/p", **kw):
    cfg = oq.QueueConfig(project=project, sprints=list(sprints), repo_root=tmp_path,
                         **{k: v for k, v in kw.items() if k in
                            ("provider", "stop_after", "pause_pct", "uat_signoff_enabled")})
    extra = {k: v for k, v in kw.items() if k in ("usage_summary_fn", "now_fn")}
    return oq.OvernightQueue(cfg, fake.ops(), **extra)


def test_step_order_and_events(tmp_path):
    f = Fake()
    st = mk(tmp_path, f).run()
    assert st.status == "done"
    names = [c[0] for c in f.calls]
    assert names == ["preflight_fix", "babysitter", "complete"] * 3
    assert [c[1] for c in f.calls][::3] == ["s1", "s2", "s3"]
    ev = f.events
    assert ev and all(e["event"] == "queue_advanced" for e in ev)
    assert all({"project", "sprint", "step", "status"} <= e.keys() for e in ev)
    assert sum(1 for e in ev if e["status"] == "advanced") == 3


def test_uat_signoff_only_when_enabled(tmp_path):
    f = Fake(); mk(tmp_path, f, sprints=("s1",), uat_signoff_enabled=True).run()
    assert f.signoffs == [True]
    f2 = Fake(); mk(tmp_path / "b", f2, sprints=("s1",)).run()
    assert f2.signoffs == [False]


def test_retry_limits_and_needs_human(tmp_path):
    f = Fake(fail={10: True})
    st = mk(tmp_path, f, sprints=("s1",)).run()
    assert f.children == 2
    assert st.attempts["10"] == 3
    assert f.labels == [10]
    assert st.needs_human == [10]
    names = [c[0] for c in f.calls]
    assert names.index("create_child") > names.index("babysitter")
    assert names[-1] == "complete"


def test_stop_after(tmp_path):
    f = Fake()
    now = datetime(2026, 1, 1, 6, 0)
    st = mk(tmp_path, f, stop_after=now - timedelta(hours=1), now_fn=lambda: now).run()
    assert st.status == "stopped" and st.stop_reason == oq.STOP_STOP_AFTER
    assert f.calls == []


def test_no_progress(tmp_path):
    f = Fake(merged=0)
    st = mk(tmp_path, f, sprints=("s1", "s2", "s3", "s4")).run()
    assert st.stop_reason == "no progress"
    assert [c[1] for c in f.calls if c[0] == "complete"] == ["s1", "s2"]


def test_usage_stop_and_ignored_without_summary(tmp_path):
    f = Fake()
    st = mk(tmp_path, f, pause_pct=80, usage_summary_fn=lambda: {"w": {"pct": 85}}).run()
    assert st.stop_reason == "usage" and f.calls == []
    f2 = Fake()
    st2 = mk(tmp_path / "x", f2, pause_pct=80, usage_summary_fn=lambda: None).run()
    assert st2.status == "done"


def test_stop_flag_between_steps(tmp_path):
    f = Fake()
    q = mk(tmp_path, f)
    orig = f.preflight
    def pre(sprint):
        r = orig(sprint); oq.request_stop("o/p", tmp_path); return r
    q.ops.preflight_fix = pre
    st = q.run()
    assert st.stop_reason == "stop_flag"
    assert [c[0] for c in f.calls] == ["preflight_fix"]
    assert st.status == "stopped"


def test_ica_exclusive(tmp_path):
    f = Fake(); q1 = mk(tmp_path, f, project="a/a", provider="ica")
    q1._acquire_ica(); q1.state.status = "running"; q1._save()
    q2 = mk(tmp_path, Fake(), project="b/b", provider="ica")
    with pytest.raises(oq.QueueRejected, match="ica"):
        q2.run()
    # non-ica provider is not restricted
    assert mk(tmp_path, Fake(), project="c/c").run().status == "done"


def test_resume_after_restart(tmp_path):
    f = Fake(boom_on="s2")
    with pytest.raises(RuntimeError):
        mk(tmp_path, f).run()
    persisted = oq.load_state("o/p", tmp_path)
    assert persisted.status == "running" and persisted.sprint_index == 1
    assert persisted.step == "babysitter"
    f2 = Fake()
    st = mk(tmp_path, f2).run()  # new engine = restart
    assert st.status == "done"
    assert f2.calls[0] == ("babysitter", "s2")  # preflight_fix for s2 not repeated
    assert [c for c in f2.calls if c[0] == "complete"] == [("complete", "s2"), ("complete", "s3")]


def test_resume_keeps_attempt_counts(tmp_path):
    f = Fake(fail={10: True})
    q = mk(tmp_path, f, sprints=("s1",))
    orig = f.create_child
    def child(p, t):
        if f.children == 1:
            raise RuntimeError("crash")
        return orig(p, t)
    q.ops.create_child = child
    with pytest.raises(RuntimeError):
        q.run()
    assert oq.load_state("o/p", tmp_path).attempts["10"] == 2
