"""Tests for #2486 — ICA concurrent session slot gate. Behavioural, no live HTTP."""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from fastapi.testclient import TestClient  # noqa: E402
from services.sprint_manager import llm_slots  # noqa: E402


@pytest.fixture(autouse=True)
def slots_env(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_LLM_SLOTS_DIR", str(tmp_path / "slots"))
    monkeypatch.setenv("COMMANDER_LLM_PROVIDER", "ica")
    monkeypatch.setenv("COMMANDER_ICA_MAX_CONCURRENCY", "2")
    monkeypatch.setattr(llm_slots, "POLL_INTERVAL_S", 0.02)
    return tmp_path / "slots"


@pytest.fixture
def client():
    from server import app
    return TestClient(app, raise_server_exceptions=False)


# AC1
def test_ac1_setting_schema_and_validation(client):
    from services.sprint_manager.settings_schema import KNOWN_FIELDS
    meta = KNOWN_FIELDS["ica_max_concurrency"]
    assert (meta["default"], meta["min"], meta["max"]) == (2, 1, 5)
    for bad in (0, 6):
        r = client.put("/api/settings", json={"ica_max_concurrency": bad})
        assert r.status_code == 422, (bad, r.status_code, r.text)


# AC2 + AC7 (cross-process, dead holder released)
def test_ac2_ac7_cross_process_and_dead_holder(slots_env):
    code = textwrap.dedent("""
        import sys, time
        from services.sprint_manager import llm_slots
        with llm_slots.acquire("ica", "coder", 7, timeout_s=5):
            print("held", flush=True)
            time.sleep(60)
    """)
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    procs = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE,
                              env=env, cwd=ROOT, text=True) for _ in range(2)]
    try:
        for p in procs:
            assert p.stdout.readline().strip() == "held"
        snap = llm_slots.snapshot()
        assert len(snap["in_use"]) == 2
        with pytest.raises(llm_slots.SlotTimeout):
            with llm_slots.acquire("ica", "tester", 1, timeout_s=0.3):
                pass
        procs[0].kill()
        procs[0].wait()
        with llm_slots.acquire("ica", "tester", 1, timeout_s=3):
            pass
    finally:
        for p in procs:
            p.kill()
            p.wait()


# AC3
def test_ac3_anthropic_is_noop():
    held = []
    for _ in range(5):
        cm = llm_slots.acquire("anthropic", "x", timeout_s=0.1)
        cm.__enter__()
        held.append(cm)
    for cm in held:
        cm.__exit__(None, None, None)


def test_ac3_estimator_spawn_runs_inside_gate(monkeypatch):
    from services.sprint_manager import estimate_issue
    seen = []
    real = llm_slots.gate

    def spy(role, issue=None, *a, **k):
        seen.append((role, issue))
        return real(role, issue, *a, **k)

    monkeypatch.setattr(llm_slots, "gate", spy)
    monkeypatch.setattr(estimate_issue, "_ESTIMATOR_MAX_RETRIES", 0, raising=False)
    monkeypatch.setattr(estimate_issue.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "err"))
    estimate_issue.run_estimator(5, {"title": "t", "body": "b"})
    assert ("estimator", 5) in seen


# AC4
def test_ac4_four_estimators_at_most_two_live(monkeypatch):
    from services.sprint_manager import estimate_issue
    lock = threading.Lock()
    live = {"n": 0, "max": 0}

    def fake_run(*a, **k):
        with lock:
            live["n"] += 1
            live["max"] = max(live["max"], live["n"])
        time.sleep(0.3)
        with lock:
            live["n"] -= 1
        return subprocess.CompletedProcess(a, 1, "", "err")

    monkeypatch.setattr(estimate_issue, "_ESTIMATOR_MAX_RETRIES", 0, raising=False)
    monkeypatch.setattr(estimate_issue.subprocess, "run", fake_run)
    ts = [threading.Thread(target=estimate_issue.run_estimator,
                           args=(i, {"title": "t", "body": "b"})) for i in range(4)]
    [t.start() for t in ts]
    [t.join(30) for t in ts]
    assert live["max"] == 2


# AC5
def test_ac5_slots_endpoint(client):
    r = client.get("/api/llm/slots")
    assert r.status_code == 200
    assert r.json() == {"provider": "ica", "cap": 2, "in_use": [], "waiting": 0}
    with llm_slots.acquire("ica", "coder", 42):
        body = client.get("/api/llm/slots").json()
        assert len(body["in_use"]) == 1
        assert body["in_use"][0]["role"] == "coder"
        assert body["in_use"][0]["issue"] == 42
        assert body["in_use"][0]["since"]
    ev = threading.Event()
    def waiter():
        with llm_slots.acquire("ica", "w", timeout_s=5):
            ev.wait(5)
    with llm_slots.acquire("ica", "a"), llm_slots.acquire("ica", "b"):
        t = threading.Thread(target=waiter); t.start()
        time.sleep(0.3)
        assert client.get("/api/llm/slots").json()["waiting"] == 1
    time.sleep(0.3); ev.set(); t.join(5)


def test_ac5_anthropic_provider_reports_no_gating(client, monkeypatch):
    monkeypatch.setenv("COMMANDER_LLM_PROVIDER", "anthropic")
    body = client.get("/api/llm/slots").json()
    assert body["provider"] == "anthropic" and body["in_use"] == []


# AC6
def test_ac6_waiting_step_status_in_dispatch_run(tmp_path, monkeypatch):
    from services.sprint_manager import dispatch_runner as dr
    run = dr.DispatchRun(run_id="r1", sprint_label="sprint-1", tickets=[1])
    seen = {}
    monkeypatch.setattr(dr, "_spawn_agent", lambda *a, **k: (True, "ok"))
    dr._CURRENT.run = run
    dr._CURRENT.repo_root = tmp_path
    try:
        def go():
            dr.default_spawn("coder", 1, "o/r")
        with llm_slots.acquire("ica", "a"), llm_slots.acquire("ica", "b"):
            t = threading.Thread(target=lambda: (setattr(dr._CURRENT, "run", run),
                                                 setattr(dr._CURRENT, "repo_root", tmp_path), go()))
            t.start()
            time.sleep(0.4)
            assert dr.load_run("r1", tmp_path)["step_status"] == "waiting for ICA slot"
        t.join(10)
        assert dr.load_run("r1", tmp_path)["step_status"] is None
    finally:
        dr._CURRENT.run = None
        dr._CURRENT.repo_root = None
