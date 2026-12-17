"""Issue #2950: stop must kill the sprint-PR gate pytest and free the label.

The gate's pytest is a long-running fake process injected through the
``run_pytest`` seam. No live HTTP, no GitHub.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

import services.sprint_manager.dispatch_runner as dr  # noqa: E402
import services.sprint_manager.merge_baseline as mb  # noqa: E402
import services.sprint_manager.pytest_runner as pr  # noqa: E402

REPO = "owner/repo"
BRANCH = "sprint/sprint-1"
RID = "gate2950"


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:  # zombie counts as dead
        out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)],
                             capture_output=True, text=True).stdout.strip()
    except Exception:
        return True
    return bool(out) and not out.startswith("Z")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_BASELINE_CHECK", "1")
    monkeypatch.setattr(dr, "_GATE_KILL_GRACE_S", 1.0)
    (tmp_path / ".commander").mkdir()
    real = dr.subprocess.run
    monkeypatch.setattr(
        dr.subprocess, "run",
        lambda cmd, **kw: types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if cmd and cmd[0] == "git" else real(cmd, **kw))
    base = mb.Baseline(project=REPO, failed=1, passed=9, skipped=0,
                       failed_test_ids=[], pytest_args="tests/ -q")
    monkeypatch.setattr(mb, "load_baseline", lambda *a, **k: base)
    procs: list = []
    started = threading.Event()

    def fake_pytest(args, *, cwd, timeout=None, env=None, isolate_db=True,
                    on_start=None, **kw):
        p = subprocess.Popen(["sleep", "60"], start_new_session=True)
        procs.append(p)
        if on_start:
            on_start(p)
        started.set()
        out, err = p.communicate()
        return types.SimpleNamespace(returncode=p.returncode, stdout="", stderr="")

    monkeypatch.setattr(pr, "run_pytest", fake_pytest)
    yield types.SimpleNamespace(root=tmp_path, procs=procs, started=started)
    for p in procs:
        try:
            os.killpg(p.pid, 9)
        except OSError:
            pass
        p.wait()
    dr._ACTIVE_PROCS.pop(f"{RID}:gate", None)


def _start_run(env):
    run = dr.DispatchRun(run_id=RID, sprint_label="sprint-1", tickets=[], repo=REPO,
                         sprint_branch=BRANCH)
    dr.save_run(run, env.root)
    result: list = []

    def go():
        result.append(dr.execute_run(
            run, repo_root=env.root, cwd=env.root, config=None,
            spawn=lambda *a, **k: (True, "ok"), verify=None))

    t = threading.Thread(target=go, daemon=True)
    t.start()
    return run, t, result


def test_stop_kills_gate_pytest_and_run_ends_stopped(env):
    run, t, result = _start_run(env)
    assert env.started.wait(15), "gate pytest never started"
    # AC3: while the gate runs, the run shows what is running.
    live = dr.load_run(RID, env.root)
    assert live["status"] == "running"
    assert live["current_step"] in ("full_suite", "baseline_gate")
    # AC1: registered
    assert f"{RID}:gate" in dr._ACTIVE_PROCS
    pid = env.procs[0].pid

    t0 = time.time()
    assert dr.request_stop(RID, env.root) is True
    t.join(timeout=15)
    assert not t.is_alive()
    assert time.time() - t0 < 10
    assert not _alive(pid)
    # AC2: stopped (not failed/done) and persisted
    assert result[0].status == "stopped"
    assert dr.load_run(RID, env.root)["status"] == "stopped"
    assert f"{RID}:gate" not in dr._ACTIVE_PROCS
    assert dr.list_dispatch_runs(env.root) == []


def test_stop_before_gate_starts_never_runs_pytest(env):
    run = dr.DispatchRun(run_id=RID, sprint_label="sprint-1", tickets=[], repo=REPO,
                         sprint_branch=BRANCH)
    dr.save_run(run, env.root)
    dr.request_stop(RID, env.root)
    out = dr.execute_run(run, repo_root=env.root, cwd=env.root, config=None,
                         spawn=lambda *a, **k: (True, "ok"), verify=None)
    assert out.status == "stopped"
    assert env.procs == []


def test_stop_during_baseline_retry_is_honoured(env, monkeypatch):
    """First measurement is empty (-> retry); stop lands before the retry runs."""
    calls = []
    stop = threading.Event()

    def fake_pytest(args, *, cwd, on_start=None, **kw):
        calls.append(cwd)
        stop.set()
        return types.SimpleNamespace(returncode=-9, stdout="nothing", stderr="")

    monkeypatch.setattr(pr, "run_pytest", fake_pytest)
    ok, msg = dr._gate_sprint_pr(
        sprint_branch=BRANCH, repo=REPO, cwd=env.root, run_id=RID,
        stop_check=stop.is_set)
    assert ok is False
    assert msg == dr.GATE_STOPPED_MSG
    assert len(calls) == 1  # retry never started


def test_new_dispatch_after_stop_is_accepted(env, monkeypatch):
    from fastapi.testclient import TestClient
    import routers.sprints as rs
    from fastapi import FastAPI

    run, t, result = _start_run(env)
    assert env.started.wait(15)
    monkeypatch.setattr(rs, "_commander_repo_root", lambda: env.root)

    app = FastAPI()
    app.include_router(rs.router)
    client = TestClient(app)

    # While running, a dispatch for the same label reuses (no new run).
    r = client.post("/api/sprints/dispatch/%s/stop" % RID)
    assert r.status_code == 200
    t.join(timeout=15)
    assert dr.load_run(RID, env.root)["status"] == "stopped"

    class _Config:
        repo_name = REPO

    monkeypatch.setattr(dr, "load_project_config", lambda cwd: _Config())
    monkeypatch.setattr("services.sprint_manager.sprint_branch.ensure_sprint_branch",
                        lambda *a, **k: BRANCH)
    monkeypatch.setattr("services.sprint_manager.agent_cli.check_gh_token",
                        lambda repo: (True, ""))
    monkeypatch.setattr(rs, "_resolve_dispatch_tickets", lambda *a, **k: [1])
    started = {}

    def fake_start_run(label, tickets, **kw):
        started["label"] = label
        return types.SimpleNamespace(to_dict=lambda: {"run_id": "new", "reused": False})

    monkeypatch.setattr(dr, "start_run", fake_start_run)
    r = client.post("/api/sprints/sprint-1/dispatch",
                    json={"all": True, "repo": REPO, "cwd": str(env.root)})
    assert r.status_code == 200, r.text
    assert r.json().get("run_id") == "new"
    assert started["label"] == "sprint-1"
