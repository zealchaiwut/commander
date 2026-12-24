"""#3089 runs continue after a restart. tmp state + fake agents; no live HTTP."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402

REPO = "o/r"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("COMMANDER_RESUME_ON_RESTART", raising=False)
    monkeypatch.setattr(dr, "_COMMANDER_ROOT", Path("/nonexistent-commander-root"))
    # run_interrupted event must not touch a real DB
    monkeypatch.setattr(dr, "_emit", lambda *a, **k: None)
    monkeypatch.setattr(dr, "load_project_config", lambda root: None)


def _running(tmp_path, rid="r1", tickets=(1, 2), done=(), label="sprint-9", **extra):
    run = dr.DispatchRun(
        run_id=rid, sprint_label=label, tickets=list(tickets), status="running",
        repo=REPO, started_at=dr._now(), cwd=str(tmp_path), started_by="autopilot",
        outcomes=[dr.StepOutcome(t, "tester", True) for t in done], **extra)
    dr.save_run(run, tmp_path)
    return run


def _load(tmp_path, rid):
    return json.loads(dr.run_path(rid, tmp_path).read_text())


def _fake_spawn(calls):
    def spawn(step, issue, repo, **kw):
        calls.append((step, issue))
        return True, "ok"
    return spawn


def _restart(tmp_path, **kw):
    dr.mark_stale_runs_interrupted(tmp_path)
    return dr.resume_interrupted_runs(tmp_path, **kw)


def _captured(monkeypatch):
    started = []
    real = dr.start_run

    def fake(label, tickets, **kw):
        started.append((label, list(tickets), kw))
        return real(label, tickets, background=False, spawn=_fake_spawn([]),
                    verify=lambda *a, **k: (True, ""), **{k: v for k, v in kw.items()
                    if k not in ("background", "spawn", "verify")})
    monkeypatch.setattr(dr, "start_run", fake)
    return started


def test_ac1_interrupted_run_resumes_once_with_remaining_tickets(tmp_path, monkeypatch):
    _running(tmp_path, tickets=(1, 2, 3), done=(1,))
    started = _captured(monkeypatch)
    ids = _restart(tmp_path)
    assert len(ids) == 1 and len(started) == 1
    label, tickets, kw = started[0]
    assert label == "sprint-9" and tickets == [2, 3]  # ticket 1 done; 2 restarts from its branch
    new = _load(tmp_path, ids[0])
    assert new["resumed_from"] == "r1"
    old = _load(tmp_path, "r1")
    assert old["status"] == "interrupted" and old["resumed_by"] == ids[0]
    # a second sweep (no new restart) does not resume again
    assert dr.resume_interrupted_runs(tmp_path) == []
    assert len(started) == 1


def test_ac1_in_progress_ticket_is_rerun(tmp_path, monkeypatch):
    _running(tmp_path, tickets=(5,), current_issue=5, current_step="coder")
    started = _captured(monkeypatch)
    _restart(tmp_path)
    assert started[0][1] == [5]


def test_ac2_second_restart_within_30_minutes_notifies_instead(tmp_path, monkeypatch):
    _running(tmp_path, rid="r2", tickets=(2,), resumed_from="r1", resumed_at=dr._now())
    started = _captured(monkeypatch)
    assert _restart(tmp_path) == []
    assert started == []
    assert _load(tmp_path, "r2")["resume_skipped"] == "second_restart_within_30m"


def test_ac2_second_restart_after_30_minutes_resumes(tmp_path, monkeypatch):
    old = "2020-01-01T00:00:00+00:00"
    _running(tmp_path, rid="r2", tickets=(2,), resumed_from="r1", resumed_at=old)
    started = _captured(monkeypatch)
    assert len(_restart(tmp_path)) == 1 and len(started) == 1


def test_ac3_never_dispatches_same_sprint_twice(tmp_path, monkeypatch):
    _running(tmp_path, rid="a", tickets=(1,))
    _running(tmp_path, rid="b", tickets=(1,))  # duplicate record, same sprint
    started = _captured(monkeypatch)
    ids = _restart(tmp_path)
    assert len(ids) == 1 and len(started) == 1


def test_ac3_active_run_for_sprint_blocks_resume(tmp_path, monkeypatch):
    _running(tmp_path, rid="a", tickets=(1,))
    dr.mark_stale_runs_interrupted(tmp_path)
    live = dr.DispatchRun(run_id="live", sprint_label="sprint-9", tickets=[1],
                          status="running", repo=REPO)
    dr.save_run(live, tmp_path)
    started = _captured(monkeypatch)
    assert dr.resume_interrupted_runs(tmp_path) == [] and started == []


def test_ac3_already_resumed_run_is_not_resumed_again(tmp_path, monkeypatch):
    _running(tmp_path, tickets=(1,))
    started = _captured(monkeypatch)
    _restart(tmp_path)
    # force the flag back on, as a buggy second sweep might
    d = _load(tmp_path, "r1")
    d["restart_pending_resume"] = True
    dr.run_path("r1", tmp_path).write_text(json.dumps(d))
    assert dr.resume_interrupted_runs(tmp_path) == []
    assert len(started) == 1


def test_nothing_remaining_does_not_dispatch(tmp_path, monkeypatch):
    _running(tmp_path, tickets=(1,), done=(1,))
    started = _captured(monkeypatch)
    assert _restart(tmp_path) == [] and started == []


def test_ac4_run_shows_resumed_after_restart_time(tmp_path, monkeypatch):
    _running(tmp_path, tickets=(1,))
    _captured(monkeypatch)
    ids = _restart(tmp_path)
    new = _load(tmp_path, ids[0])
    assert new["resumed_from"] == "r1" and new["resumed_at"]
    # surfaced through the run API
    from fastapi.testclient import TestClient
    import apps.dashboard.server as srv  # noqa: F401
    assert "resumed_at" in dr.DispatchRun(run_id="x", sprint_label="s", tickets=[]).to_dict()


def test_ac5_setting_defaults_on_and_can_be_turned_off(tmp_path, monkeypatch):
    assert dr.resume_on_restart_enabled() is True
    monkeypatch.setenv("COMMANDER_RESUME_ON_RESTART", "0")
    assert dr.resume_on_restart_enabled() is False
    _running(tmp_path, tickets=(1,))
    started = _captured(monkeypatch)
    assert _restart(tmp_path) == [] and started == []
    assert _load(tmp_path, "r1")["resume_skipped"] == "disabled"
