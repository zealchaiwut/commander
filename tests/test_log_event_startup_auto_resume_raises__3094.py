"""#3094 startup auto-resume failure is logged + evented; shared runtime never double-resumes."""
from __future__ import annotations

import json
import logging
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402
import startup_hooks  # noqa: E402


class _Slog:
    def __init__(self):
        self.events = []

    def event(self, name, **kw):
        self.events.append((name, kw))


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("COMMANDER_RESUME_ON_RESTART", raising=False)
    monkeypatch.setattr(dr, "_emit", lambda *a, **k: None)
    monkeypatch.setattr(dr, "load_project_config", lambda root: None)


def _boom(*a, **k):
    raise RuntimeError("kaboom")


def _startup(monkeypatch, tmp_path, resume):
    import routers.sprints as rs
    monkeypatch.setattr(rs, "_commander_repo_root", lambda: tmp_path)
    monkeypatch.setattr(dr, "mark_stale_runs_interrupted", lambda root: 0)
    monkeypatch.setattr(dr, "resume_interrupted_runs", resume)
    import db as _db
    recorded = []
    monkeypatch.setattr(_db, "record_dispatch_event",
                        lambda *a, **k: recorded.append((a, k)) or 1)
    slog = _Slog()
    startup_hooks.run_startup_checks(slog)  # must not raise
    return slog, recorded


def test_raise_is_logged_with_traceback(monkeypatch, tmp_path, caplog):
    with caplog.at_level(logging.ERROR):
        _startup(monkeypatch, tmp_path, _boom)
    recs = [r for r in caplog.records if r.exc_info]
    assert recs and "kaboom" in str(recs[0].exc_info[1])


def test_raise_emits_resume_failed_event_and_startup_completes(monkeypatch, tmp_path):
    slog, recorded = _startup(monkeypatch, tmp_path, _boom)
    names = [n for n, _ in slog.events]
    assert "dispatch.resume_failed" in names
    kw = dict(slog.events)["dispatch.resume_failed"]
    assert "kaboom" in kw["error"] and "Traceback" in kw["traceback"]


def test_raise_recorded_for_dashboard_feed(monkeypatch, tmp_path):
    _, recorded = _startup(monkeypatch, tmp_path, _boom)
    assert recorded and recorded[0][0][0] == "dispatch.resume_failed"
    assert "kaboom" in recorded[0][1]["payload"]["error"]


def test_success_emits_no_failure_event(monkeypatch, tmp_path):
    slog, recorded = _startup(monkeypatch, tmp_path, lambda root: ["x"])
    names = [n for n, _ in slog.events]
    assert "dispatch.resume_failed" not in names and "dispatch.resumed_after_restart" in names
    assert not recorded


def test_two_dashboards_same_runtime_resume_once(monkeypatch, tmp_path):
    run = dr.DispatchRun(
        run_id="r1", sprint_label="sprint-9", tickets=[1, 2], status="running",
        repo="o/r", started_at=dr._now(), cwd=str(tmp_path), started_by="autopilot")
    dr.save_run(run, tmp_path)
    dr.mark_stale_runs_interrupted(tmp_path)

    starts = []
    lock = threading.Lock()
    n = [0]

    def fake_start(label, tickets, **kw):
        with lock:
            n[0] += 1
            rid = f"new{n[0]}"
            starts.append(rid)
        # make it visible as an active run, as a real start would
        return dr.DispatchRun(run_id=rid, sprint_label=label, tickets=list(tickets),
                              status="running", repo=kw.get("repo"))

    monkeypatch.setattr(dr, "start_run", fake_start)
    monkeypatch.setattr(dr, "list_dispatch_runs", lambda *a, **k: [])
    results = []
    barrier = threading.Barrier(2)

    def dash():
        barrier.wait()
        results.append(dr.resume_interrupted_runs(tmp_path))

    ts = [threading.Thread(target=dash) for _ in range(2)]
    [t.start() for t in ts]
    [t.join(30) for t in ts]
    assert len(starts) == 1
    assert sorted(len(r) for r in results) == [0, 1]
    data = json.loads(dr.run_path("r1", tmp_path).read_text())
    assert data["resumed_by"] == starts[0]
