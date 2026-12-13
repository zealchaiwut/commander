"""Issue #2864 — cmdr status report. In-process stub server on 127.0.0.1, no live HTTP."""
import io
import json
import sys
import threading
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
import cmdr  # noqa: E402

STATE = {"caps": ["status"], "status": {}}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/api/version":
            obj = {"sha": "x", "branch": "b", "env": "t", "capabilities": STATE["caps"]}
        elif p == "/api/status":
            obj = STATE["status"]
        else:
            obj = {}
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


@pytest.fixture(scope="module")
def url():
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.fixture(autouse=True)
def reset():
    STATE["caps"] = ["status"]
    STATE["status"] = {}


def run(url, *argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cmdr.main(list(argv), env={"COMMANDER_URL": url, "COMMANDER_PROJECT": "o/r"})
    return code, out.getvalue(), err.getvalue()


def running_project(**na):
    return {"project": "commander", "running": {
        "label": "sprint-9", "done": 4, "failed": 0, "running": 1, "queued": 2, "total": 7,
        "current_issue": 55, "current_step": "tester", "elapsed": 1200,
        "step_elapsed": 90, "current_title": "Do thing"},
        "needs_attention": na}


def test_ac1_running_sprint_report(url):
    STATE["status"] = {"projects": [running_project()]}
    code, out, _ = run(url, "status")
    assert code == 0
    assert "█" in out and "░" in out
    assert "4/7" in out
    assert "✓4" in out and "✕0" in out and "●1" in out and "○2" in out
    assert "#55" in out and "tester" in out
    assert "1 running sprint" in out
    assert "Needs you" not in out


def test_ac2_failed_ticket_and_uat_needs_you(url):
    STATE["status"] = {"projects": [
        running_project(failed=[{"issue": 61, "reason": "tests failed"}]),
        {"project": "other", "running": None,
         "needs_attention": {"uat_sprints": [{"label": "sprint-7"}]}},
    ]}
    code, out, _ = run(url, "status")
    assert code == 0
    assert "✕ #61 tests failed" in out
    needs = [l for l in out.splitlines() if l.startswith("Needs you")]
    assert len(needs) == 1 and "sprint-7" in needs[0]
    assert "idle: other" in out


def test_ac3_json_parses_with_same_counts(url):
    STATE["status"] = {"projects": [running_project()]}
    code, out, _ = run(url, "status", "--json")
    assert code == 0
    r = json.loads(out)["projects"][0]["running"]
    assert (r["done"], r["total"], r["running"], r["queued"]) == (4, 7, 1, 2)


def test_ac4_stale_sprint_not_shown(url):
    from routers.status_projects import _uat_sprints
    # closed issues are not in the open mirror; an old sprint with none open must not appear
    issues = [{"number": 1, "labels": [{"name": "sprint-3"}, {"name": "uat"}]},
              {"number": 2, "labels": [{"name": "sprint-3"}, {"name": "in-progress"}]},
              {"number": 3, "labels": [{"name": "sprint-8"}, {"name": "uat"}]}]
    assert _uat_sprints(issues) == [{"label": "sprint-8"}]
    assert _uat_sprints([]) == []
    STATE["status"] = {"projects": [{"project": "commander", "running": None,
                                     "needs_attention": {"uat_sprints": []}}]}
    code, out, _ = run(url, "status")
    assert "sprint-" not in out and "Needs you" not in out


def test_ac5_exit_codes(url):
    STATE["caps"] = []
    code, _, _ = run(url, "status")
    assert code == 6
    code, _, _ = run("http://127.0.0.1:1", "status")
    assert code == 5


def test_watch_unchanged_prints_header_only(url, monkeypatch):
    STATE["status"] = {"projects": [running_project()]}
    calls = {"n": 0}

    def fake_sleep(_):
        calls["n"] += 1
        if calls["n"] >= 2:
            raise KeyboardInterrupt
    monkeypatch.setattr(cmdr.time, "sleep", fake_sleep)
    code, out, _ = run(url, "status", "--watch", "1")
    lines = out.splitlines()
    assert lines[-1].startswith("Commander ·") and "4/7" not in lines[-1]
    assert out.count("4/7") == 1
