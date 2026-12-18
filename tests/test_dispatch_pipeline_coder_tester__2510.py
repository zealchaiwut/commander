"""AC tests for pipelined dispatch (issue #2510). Stub spawn, no agents, no live HTTP."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402
from services.sprint_manager.dispatch_runner import (  # noqa: E402
    DispatchRun, execute_run, load_project_config, load_run, request_stop,
    run_state, start_run,
)


class Spawn:
    def __init__(self, fail_on=(), gate=None):
        self.events = []  # (kind, step, issue)
        self.fail_on = set(fail_on)
        self.gate = gate or {}  # (step, issue) -> threading.Event to wait on
        self.lock = threading.Lock()
        self.started = {}

    def __call__(self, step, issue, repo, *, cwd, baseline_note, **kw):
        with self.lock:
            self.events.append(("start", step, issue))
            self.started[(step, issue)] = threading.Event()
        self.started[(step, issue)].set()
        g = self.gate.get((step, issue))
        if g is not None:
            assert g.wait(10), "gate timeout"
        else:
            time.sleep(0.02)
        with self.lock:
            self.events.append(("end", step, issue))
        if (step, issue) in self.fail_on:
            return False, "boom"
        return True, "ok"

    def idx(self, kind, step, issue):
        return self.events.index((kind, step, issue))


def _run(tickets, pipeline=True):
    return DispatchRun(run_id="r2510", sprint_label="sprint-1", tickets=list(tickets),
                       repo="o/r", pipeline=pipeline)


def _wait(cond, t=10):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_default_sequential_and_request_override(tmp_path):
    sp = Spawn()
    run = start_run("s", [1, 2], repo="o/r", repo_root=tmp_path, cwd=tmp_path,
                    spawn=sp, verify=None, background=False)
    assert run.pipeline is False
    assert [e[1:] for e in sp.events if e[0] == "start"] == [
        ("coder", 1), ("tester", 1), ("coder", 2), ("tester", 2)]
    run2 = start_run("s", [1], repo="o/r", repo_root=tmp_path, cwd=tmp_path,
                     spawn=Spawn(), verify=None, background=False, pipeline=True)
    assert run2.pipeline is True


def test_sprint_yaml_enables_pipeline(tmp_path):
    clone = tmp_path / "main"
    clone.mkdir()
    (tmp_path / ".commander").mkdir()
    (tmp_path / ".commander" / "sprint.yaml").write_text(
        "agents:\n  coder_prompt_template: c {issue_url}\n  tester_prompt_template: t {issue_url}\n"
        "worktrees:\n  coder: /tmp/c\n  tester: /tmp/t\ndispatch:\n  pipeline: true\n")
    cfg = load_project_config(clone)
    assert cfg.pipeline is True
    run = start_run("s", [1], repo="o/r", repo_root=tmp_path, cwd=tmp_path,
                    spawn=Spawn(), verify=None, background=False, config=cfg)
    assert run.pipeline is True
    # request override wins
    run = start_run("s", [1], repo="o/r", repo_root=tmp_path, cwd=tmp_path,
                    spawn=Spawn(), verify=None, background=False, config=cfg, pipeline=False)
    assert run.pipeline is False


def test_coder_overlaps_tester_and_one_per_role(tmp_path):
    g = threading.Event()
    sp = Spawn(gate={("tester", 1): g})
    run = _run([1, 2, 3])
    th = threading.Thread(target=execute_run, args=(run,), kwargs=dict(
        repo_root=tmp_path, cwd=tmp_path, spawn=sp, verify=None, deps_fn=lambda i: []))
    th.start()
    assert _wait(lambda: ("tester", 1) in sp.started and ("coder", 2) in sp.started)
    # coder N+1 ran while tester N still in flight
    assert ("end", "tester", 1) not in sp.events
    g.set()
    th.join(15)
    assert run.status != "failed"
    # at most one coder and one tester at once
    for role in ("coder", "tester"):
        live = 0
        for kind, step, _ in sp.events:
            if step != role:
                continue
            live += 1 if kind == "start" else -1
            assert live <= 1


def test_tester_order_preserved(tmp_path):
    g1 = threading.Event()
    sp = Spawn(gate={("tester", 1): g1})
    run = _run([1, 2, 3])
    th = threading.Thread(target=execute_run, args=(run,), kwargs=dict(
        repo_root=tmp_path, cwd=tmp_path, spawn=sp, verify=None, deps_fn=lambda i: []))
    th.start()
    assert _wait(lambda: ("coder", 3) in sp.started)  # coders ran ahead
    assert ("tester", 2) not in sp.started  # tester 2 waits for tester 1
    g1.set()
    th.join(15)
    testers = [e[2] for e in sp.events if e[:2] == ("start", "tester")]
    assert testers == [1, 2, 3]
    assert sp.idx("end", "tester", 1) < sp.idx("start", "tester", 2)
    assert sp.idx("end", "tester", 2) < sp.idx("start", "tester", 3)


def test_dependency_gating(tmp_path):
    g1 = threading.Event()
    sp = Spawn(gate={("tester", 2): g1})
    run = _run([1, 2, 3])
    deps = {3: [2]}
    th = threading.Thread(target=execute_run, args=(run,), kwargs=dict(
        repo_root=tmp_path, cwd=tmp_path, spawn=sp, verify=None,
        deps_fn=lambda i: deps.get(i, [])))
    th.start()
    assert _wait(lambda: ("tester", 2) in sp.started)
    time.sleep(0.5)
    assert ("coder", 3) not in sp.started  # blocked until tester 2 passes
    g1.set()
    th.join(15)
    assert sp.idx("end", "tester", 2) < sp.idx("start", "coder", 3)


def test_independent_ticket_starts_immediately(tmp_path):
    g1 = threading.Event()
    sp = Spawn(gate={("tester", 1): g1})
    run = _run([1, 2])
    th = threading.Thread(target=execute_run, args=(run,), kwargs=dict(
        repo_root=tmp_path, cwd=tmp_path, spawn=sp, verify=None, deps_fn=lambda i: []))
    th.start()
    assert _wait(lambda: ("coder", 2) in sp.started)
    g1.set()
    th.join(15)


def test_tester_failure_stops_new_coders(tmp_path):
    g = threading.Event()
    sp = Spawn(fail_on={("tester", 1)}, gate={("tester", 1): g, ("coder", 2): threading.Event()})
    run = _run([1, 2, 3])
    th = threading.Thread(target=execute_run, args=(run,), kwargs=dict(
        repo_root=tmp_path, cwd=tmp_path, spawn=sp, verify=None, deps_fn=lambda i: []))
    th.start()
    assert _wait(lambda: ("coder", 2) in sp.started)
    g.set()  # tester 1 fails while coder 2 in flight
    assert _wait(lambda: ("end", "tester", 1) in sp.events)
    time.sleep(0.3)
    sp.gate[("coder", 2)].set()  # in-flight coder allowed to finish
    th.join(15)
    assert ("end", "coder", 2) in sp.events
    assert ("start", "coder", 3) not in sp.events
    assert ("start", "tester", 2) not in sp.events
    assert run.status == "failed"
    assert run.failed_issue == 1


def test_stop_request(tmp_path):
    g = threading.Event()
    sp = Spawn(gate={("tester", 1): g})
    run = _run([1, 2, 3])
    dr.save_run(run, tmp_path)
    th = threading.Thread(target=execute_run, args=(run,), kwargs=dict(
        repo_root=tmp_path, cwd=tmp_path, spawn=sp, verify=None, deps_fn=lambda i: []))
    th.start()
    assert _wait(lambda: ("tester", 1) in sp.started)
    assert request_stop(run.run_id, tmp_path)
    g.set()
    th.join(15)
    assert not th.is_alive()
    assert run.status == "stopped"
    assert ("start", "tester", 2) not in sp.events


def test_status_payload_and_endpoint(tmp_path, monkeypatch):
    g = threading.Event()
    g2 = threading.Event()
    sp = Spawn(gate={("tester", 1): g, ("coder", 2): g2})
    run = _run([1, 2])
    dr.save_run(run, tmp_path)
    th = threading.Thread(target=execute_run, args=(run,), kwargs=dict(
        repo_root=tmp_path, cwd=tmp_path, spawn=sp, verify=None, deps_fn=lambda i: []))
    th.start()
    assert _wait(lambda: ("tester", 1) in sp.started and ("coder", 2) in sp.started)
    assert _wait(lambda: len(run.to_dict()["current_steps"]) == 2)
    state = run_state(run.run_id, tmp_path)
    pairs = {(s["issue"], s["step"]) for s in state["current_steps"]}
    assert pairs == {(1, "tester"), (2, "coder")}
    assert "current_issue" in state and "current_step" in state

    import routers.sprints as sprints
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    monkeypatch.setattr(sprints, "_commander_repo_root", lambda: tmp_path)
    app = FastAPI()
    app.include_router(sprints.router)
    body = TestClient(app).get(f"/api/sprints/dispatch/{run.run_id}").json()
    assert len(body["current_steps"]) == 2
    assert body["pipeline"] is True
    g.set()
    g2.set()
    th.join(15)


def test_concurrency_cap_queues(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_MAX_AGENTS", "1")
    cur = {"n": 0, "max": 0}
    lock = threading.Lock()

    def spawn(step, issue, repo, *, cwd, baseline_note, **kw):
        with lock:
            cur["n"] += 1
            cur["max"] = max(cur["max"], cur["n"])
        time.sleep(0.1)
        with lock:
            cur["n"] -= 1
        return True, "ok"

    run = _run([1, 2, 3])
    execute_run(run, repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None,
                deps_fn=lambda i: [])
    assert cur["max"] == 1
    assert run.status != "failed"
