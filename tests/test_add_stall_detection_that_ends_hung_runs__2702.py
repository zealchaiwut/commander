"""Stall / crash detection ends hung runs (issue #2702).

Injected clock + fake process: no sleeping, no live HTTP, no real kills.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

from services.sprint_manager import dispatch_runner as dr  # noqa: E402
from services.sprint_manager import stall_detector as sd  # noqa: E402


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class FakeProc:
    """communicate(timeout) advances the clock by `step` and runs `on_poll`."""
    def __init__(self, clock, step=60.0, on_poll=None, pid=os.getpid(), exit_after=None):
        self.clock, self.step, self.on_poll = clock, step, on_poll
        self.pid, self.returncode, self.exit_after, self.polls = pid, None, exit_after, 0

    def communicate(self, timeout=None):
        if self.returncode is not None or timeout is None:
            return "out", "err"
        self.polls += 1
        if self.exit_after and self.polls >= self.exit_after:
            self.returncode = 0
            return "out", "err"
        self.clock.t += self.step
        if self.on_poll:
            self.on_poll(self)
        raise subprocess.TimeoutExpired("x", timeout)


@pytest.fixture
def killed(monkeypatch):
    calls = []
    monkeypatch.setattr(dr, "_kill_group", lambda pid, sig=None: calls.append(pid) or True)
    return calls


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("COMMANDER_STALL_MINUTES", raising=False)
    monkeypatch.setattr(sd, "pid_alive", lambda pid: True)


def _watch(proc, clock, tmp_path, **kw):
    return dr._watch_agent(proc, timeout=10**9, run_id="r1", repo_root=tmp_path,
                           clock=clock, poll_s=0.01, **kw)


# --- setting ---------------------------------------------------------------
def test_default_is_30(monkeypatch):
    from services.sprint_manager import settings_repo
    monkeypatch.setattr(settings_repo, "get_setting_scoped", lambda *a, **k: None)
    assert sd.get_stall_minutes() == 30
    from services.sprint_manager.settings_schema import KNOWN_FIELDS
    assert KNOWN_FIELDS["stall_minutes"]["default"] == 30


def test_override_via_env_and_settings(monkeypatch):
    monkeypatch.setenv("COMMANDER_STALL_MINUTES", "1")
    assert sd.get_stall_minutes() == 1
    monkeypatch.delenv("COMMANDER_STALL_MINUTES")
    from services.sprint_manager import settings_repo
    monkeypatch.setattr(settings_repo, "get_setting_scoped",
                        lambda *a, **k: {"stall_minutes": 7})
    assert sd.get_stall_minutes() == 7


# --- detection -------------------------------------------------------------
def test_stalled(tmp_path, killed, monkeypatch):
    monkeypatch.setenv("COMMANDER_STALL_MINUTES", "10")
    c = Clock()
    p = FakeProc(c, step=60)
    verdict, _, _ = _watch(p, c, tmp_path)
    assert verdict == "stalled" and killed == [p.pid]


def test_below_threshold_not_stalled(tmp_path, killed, monkeypatch):
    monkeypatch.setenv("COMMANDER_STALL_MINUTES", "10")
    c = Clock()
    p = FakeProc(c, step=60, exit_after=9)  # exits after 8 min of silence
    verdict, _, _ = _watch(p, c, tmp_path)
    assert verdict is None and killed == []


def test_custom_stall_minutes(tmp_path, killed, monkeypatch):
    monkeypatch.setenv("COMMANDER_STALL_MINUTES", "2")
    c = Clock()
    p = FakeProc(c, step=60)
    verdict, _, _ = _watch(p, c, tmp_path)
    assert verdict == "stalled" and p.polls <= 3


def test_activity_resets_timer(tmp_path, killed, monkeypatch):
    monkeypatch.setenv("COMMANDER_STALL_MINUTES", "10")
    c = Clock()
    hb = sd.heartbeat_path("r1", tmp_path)

    def beat(p):
        if p.polls % 5 == 0:  # heartbeat every 5 min, far beyond 10 min total
            sd.touch_heartbeat(hb, now=c.t)
    p = FakeProc(c, step=60, on_poll=beat, exit_after=60)
    verdict, _, _ = _watch(p, c, tmp_path)
    assert verdict is None and killed == []


def test_crashed_process_gone(tmp_path, killed, monkeypatch):
    monkeypatch.setattr(sd, "pid_alive", lambda pid: False)
    c = Clock()
    p = FakeProc(c, step=1)
    verdict, _, _ = _watch(p, c, tmp_path)
    assert verdict == "crashed"


def test_evaluate_unit():
    assert sd.evaluate(last_activity_at=0, now=1799, stall_minutes=30) is None
    assert sd.evaluate(last_activity_at=0, now=1800, stall_minutes=30) == "stalled"
    assert sd.evaluate(last_activity_at=0, now=1, stall_minutes=30, process_alive=False) == "crashed"


# --- persistence + events via execute_run ------------------------------------
def _run(tickets=(5,)):
    return dr.DispatchRun(run_id="rid1", sprint_label="sprint-1", repo="o/a",
                          tickets=list(tickets), status="queued")


@pytest.mark.parametrize("reason", ["stalled", "crashed"])
def test_run_ends_with_stop_reason_persisted(tmp_path, monkeypatch, reason):
    events = []
    import db
    monkeypatch.setattr(db, "record_dispatch_event",
                        lambda t, **kw: events.append((t, kw)))

    def spawn(step, issue, repo, **kw):
        dr._CURRENT.stop_reason = reason
        return False, "x"
    out = dr.execute_run(_run(), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    assert out.status == "failed" and out.stop_reason == reason
    assert dr.load_run("rid1", tmp_path)["stop_reason"] == reason
    stopped = [kw for t, kw in events if t == "run_stopped"]
    assert stopped and stopped[0]["payload"]["stop_reason"] == reason


def test_missing_events_feed_still_completes(tmp_path, monkeypatch):
    import db

    def boom(*a, **k):
        raise RuntimeError("no feed")
    monkeypatch.setattr(db, "record_dispatch_event", boom)

    def spawn(step, issue, repo, **kw):
        dr._CURRENT.stop_reason = "stalled"
        return False, "x"
    out = dr.execute_run(_run(), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    assert out.stop_reason == "stalled" and out.error is None


def test_plain_failure_not_marked_stalled(tmp_path):
    out = dr.execute_run(_run(), repo_root=tmp_path, cwd=tmp_path,
                         spawn=lambda *a, **k: (False, "boom"), verify=None)
    assert out.stop_reason not in ("stalled", "crashed")


# --- /api/status ---------------------------------------------------------------
def test_status_lists_stalled_runs(tmp_path):
    from routers import status_projects as sp
    run = _run()
    run.status, run.stop_reason = "failed", "stalled"
    dr.save_run(run, tmp_path)
    got = sp._stalled_runs("o/a", tmp_path)
    assert [g["stop_reason"] for g in got] == ["stalled"]
    assert got[0]["run_id"] == "rid1"
