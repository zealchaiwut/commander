"""AC tests for #2909: stream agent output to a log file and serve its tail. No live HTTP."""
from __future__ import annotations

import json
import stat
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

import server  # noqa: E402
from routers import system_service as ss  # noqa: E402
from services.sprint_manager import dispatch_runner as dr  # noqa: E402

FAKE = """#!/usr/bin/env python3
import json, sys, time
def p(o):
    print(json.dumps(o), flush=True)
p({"type": "system", "subtype": "init", "model": "m"})
time.sleep(1.5)
p({"type": "assistant", "message": {"content": [{"type": "text", "text": "working on it"}]}})
time.sleep(1.5)
p({"type": "result", "subtype": "success", "is_error": False, "result": "ok",
   "usage": {"input_tokens": 1, "output_tokens": 1}})
"""


@pytest.fixture
def fake_bin(tmp_path, monkeypatch):
    b = tmp_path / "fake-claude"
    b.write_text(FAKE)
    b.chmod(b.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("COMMANDER_CLAUDE_BIN", str(b))
    return b


def test_log_grows_while_step_runs_and_endpoint_returns_tail(tmp_path, fake_bin, monkeypatch):
    monkeypatch.setattr(dr, "_watch_agent", dr._watch_agent)  # real watcher
    dr._CURRENT.run_id = "run2909"
    dr._CURRENT.repo_root = tmp_path
    result = {}

    def go():
        dr._CURRENT.run_id = "run2909"
        dr._CURRENT.repo_root = tmp_path
        result["r"] = dr._spawn_agent("coder", 77, "o/r", cwd=tmp_path, baseline_note="",
                                      prompt="do it", timeout=60)

    t = threading.Thread(target=go)
    t.start()
    log = dr.dispatch_log_path("run2909", 77, "coder", tmp_path)
    sizes = []
    deadline = time.time() + 20
    while t.is_alive() and time.time() < deadline:
        if log.exists():
            sizes.append(log.stat().st_size)
        time.sleep(0.2)
    t.join(30)
    assert len(set(sizes)) >= 2, f"log did not grow during run: {sizes}"
    assert sizes[0] < log.stat().st_size

    monkeypatch.setattr(server, "_commander_repo_root", lambda *a, **k: tmp_path, raising=False)
    import routers.sprints as sp
    monkeypatch.setattr(sp, "_commander_repo_root", lambda *a, **k: tmp_path)
    c = TestClient(server.app)
    r = c.get("/api/sprints/dispatch/run2909/log", params={"issue": 77, "step": "coder", "tail": 2})
    assert r.status_code == 200
    lines = r.text.strip().splitlines()
    assert len(lines) == 2 and "[done]" in lines[-1]
    full = c.get("/api/sprints/dispatch/run2909/log", params={"issue": 77, "step": "coder"}).text
    assert "working on it" in full and not full.lstrip().startswith("{")


def test_success_detection_unchanged_by_streaming(tmp_path, fake_bin):
    dr._CURRENT.run_id = "run2909b"
    dr._CURRENT.repo_root = tmp_path
    ok, _ = dr._spawn_agent("coder", 78, "o/r", cwd=tmp_path, baseline_note="", prompt="x", timeout=60)
    assert ok is True


def test_failure_detected_from_final_result_event(tmp_path, monkeypatch):
    b = tmp_path / "bad"
    b.write_text("#!/usr/bin/env python3\nimport json\n"
                 "print(json.dumps({'type':'result','subtype':'error_max_turns','is_error':True,'result':'boom'}))\n")
    b.chmod(0o755)
    monkeypatch.setenv("COMMANDER_CLAUDE_BIN", str(b))
    dr._CURRENT.run_id = "run2909c"
    dr._CURRENT.repo_root = tmp_path
    ok, _ = dr._spawn_agent("coder", 79, "o/r", cwd=tmp_path, baseline_note="", prompt="x", timeout=60)
    assert ok is False


def test_log_endpoint_404_and_bad_step(tmp_path, monkeypatch):
    import routers.sprints as sp
    monkeypatch.setattr(sp, "_commander_repo_root", lambda *a, **k: tmp_path)
    c = TestClient(server.app)
    assert c.get("/api/sprints/dispatch/nope/log", params={"issue": 1, "step": "coder"}).status_code == 404
    assert c.get("/api/sprints/dispatch/nope/log", params={"issue": 1, "step": "../x"}).status_code in (400, 404)


def test_every_listed_capability_route_responds():
    c = TestClient(server.app, raise_server_exceptions=False)  # DB state is not under test
    listed = ss.registered_capabilities(server.app)
    assert listed
    for name in listed:
        method, tmpl = ss.CAPABILITY_ROUTES[name]
        path = tmpl.format(sprint_label="sprint-1", run_id="x")
        r = c.request(method, path, json={} if method == "POST" else None)
        assert r.status_code != 405, f"{name}: {method} {path} -> {r.status_code}"
        # A route that exists never answers with the router's generic missing-route body.
        assert not (r.status_code == 404 and r.json() == {"detail": "Not Found"}), \
            f"{name}: {method} {path} is not routed"
    # listed capabilities exactly those whose routes are registered
    assert set(listed) <= set(ss.CAPABILITY_ROUTES)
    assert set(c.get("/api/version").json()["capabilities"]) == set(listed)


def test_existing_runs_log_tail_route_still_registered():
    keys = set(ss.iter_route_keys(server.app.routes))
    assert any(m == "GET" and p.endswith("/log/tail") and "/runs/" in p for m, p in keys)
