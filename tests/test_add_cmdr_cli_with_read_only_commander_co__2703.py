"""Issue #2703 — cmdr CLI. Runs against a local in-process stub server (127.0.0.1)."""
import ast
import io
import json
import subprocess
import sys
import threading
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "cmdr.py"
sys.path.insert(0, str(ROOT / "scripts"))
import cmdr  # noqa: E402

TOKEN = "s3cr3t-token-xyz"
CAPS = ["runs", "status", "usage_summary"]
SEEN = []
STATE = {"caps": CAPS, "preflight": {"ok": True}}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        SEEN.append((self.path, self.headers.get("Authorization")))
        p = self.path.split("?")[0]
        if p == "/api/version":
            return self._send(200, {"sha": "abc123", "branch": "develop", "env": "uat",
                                    "capabilities": STATE["caps"]})
        if p == "/api/status":
            return self._send(200, {"running": 1, "sprint": "sprint-9"})
        if p == "/api/board":
            return self._send(200, {"sections": {"backlog": [{"number": 1, "title": "A"}],
                                                 "sit": [{"number": 2, "title": "B"}]}})
        if p == "/api/sprints/sprint-9/runs":
            return self._send(200, [{"run_id": "r1", "state": "done"}])
        if p == "/api/sprints/dispatch/r1":
            return self._send(200, {"run_id": "r1", "state": "done"})
        if p.startswith("/api/sprints/dispatch/"):
            return self._send(404, {"detail": "run not found"})
        if p == "/api/sprint-status":
            return self._send(200, {"running_sprints": [{"sprint_label": "sprint-9"}]})
        if p == "/runs/sprint-9/5/coder/log/tail":
            return self._send(200, {"content": "\n".join(f"line{i}" for i in range(50))})
        if p == "/api/usage/summary":
            return self._send(200, {"window": "7d", "providers": {"claude": {"total": 10, "calls": 2}}})
        if p == "/api/sprints/sprint-9/preflight":
            return self._send(200, STATE["preflight"])
        if p == "/api/sprints/clash/preflight":
            return self._send(409, {"detail": "busy"})
        self._send(404, {"detail": "nope"})


@pytest.fixture(scope="module")
def url():
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.fixture(autouse=True)
def reset():
    SEEN.clear()
    STATE["caps"] = CAPS
    STATE["preflight"] = {"ok": True}


def run(url, *argv, env=None):
    e = {"COMMANDER_URL": url, "COMMANDER_PROJECT": "o/r"}
    e.update(env or {})
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cmdr.main(list(argv), env=e)
    return code, out.getvalue(), err.getvalue()


def test_ac1_stdlib_only_and_runs_via_python3():
    tree = ast.parse(SCRIPT.read_text())
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module.split(".")[0])
    assert mods <= set(sys.stdlib_module_names)
    r = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and "version" in r.stdout


def test_ac2_installer_idempotent(tmp_path):
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
    for _ in range(2):
        subprocess.run(["bash", str(ROOT / "scripts" / "install_shell_shortcuts.sh")],
                       env=env, capture_output=True, text=True, check=True)
    txt = (tmp_path / ".commander.zsh").read_text()
    assert txt.count("cmdr()") == 1 and "cmdr.py" in txt


def test_ac3_config_precedence(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text('url="http://file:1"\nproject="file/p"\ntoken="ft"\n')
    c = cmdr.load_config(env={}, config_path=f)
    assert (c["url"], c["project"], c["token"]) == ("http://file:1", "file/p", "ft")
    c = cmdr.load_config(env={"COMMANDER_URL": "http://env:2", "COMMANDER_PROJECT": "e/p",
                              "COMMANDER_API_TOKEN": "et"}, config_path=f)
    assert (c["url"], c["project"], c["token"]) == ("http://env:2", "e/p", "et")
    c = cmdr.load_config(args_url="http://cli:3", env={"COMMANDER_URL": "http://env:2"}, config_path=f)
    assert c["url"] == "http://cli:3"
    c = cmdr.load_config(env={}, config_path=tmp_path / "missing.toml")
    assert c["url"] == "http://localhost:8000"


def test_ac4_token_sent_and_never_printed(url):
    code, out, err = run(url, "status", env={"COMMANDER_API_TOKEN": TOKEN})
    assert code == 0
    assert SEEN and all(a == f"Bearer {TOKEN}" for _, a in SEEN)
    assert TOKEN not in out + err
    code, out, err = run(url, "run", "zzz", env={"COMMANDER_API_TOKEN": TOKEN})
    assert code == 3 and TOKEN not in out + err
    code, out, err = run("http://127.0.0.1:1", "status", env={"COMMANDER_API_TOKEN": TOKEN})
    assert code == 5 and TOKEN not in out + err


def test_ac5_version(url):
    code, out, _ = run(url, "version")
    assert code == 0 and "abc123" in out
    code, out, _ = run(url, "version", "--json")
    assert json.loads(out)["sha"] == "abc123"


def test_ac6_status_and_watch(url, monkeypatch):
    code, out, _ = run(url, "status")
    assert code == 0 and "sprint-9" in out
    assert json.loads(run(url, "status", "--json")[1])["running"] == 1
    sleeps = []

    def fake_sleep(s):
        sleeps.append(s)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(cmdr.time, "sleep", fake_sleep)
    code, out, _ = run(url, "status", "--watch", "2")
    assert code == 0 and sleeps == [120, 120] and out.count("sprint-9") == 2


def test_ac7_board(url):
    code, out, _ = run(url, "board")
    assert code == 0
    assert "backlog (1)" in out and "#1 A" in out and "sit (1)" in out and "#2 B" in out
    assert "sections" in json.loads(run(url, "board", "--json")[1])


def test_ac8_runs_and_run(url):
    code, out, _ = run(url, "runs", "sprint-9")
    assert code == 0 and "r1" in out
    assert json.loads(run(url, "runs", "sprint-9", "--json")[1])[0]["run_id"] == "r1"
    code, out, _ = run(url, "run", "r1")
    assert code == 0 and "done" in out
    assert json.loads(run(url, "run", "r1", "--json")[1])["run_id"] == "r1"


def test_ac9_log_tail(url):
    code, out, _ = run(url, "log", "5", "coder")
    assert code == 0 and len(out.splitlines()) == 50
    code, out, _ = run(url, "log", "5", "coder", "--tail", "20")
    assert code == 0 and out.splitlines() == [f"line{i}" for i in range(30, 50)]
    d = json.loads(run(url, "log", "5", "coder", "--tail", "3", "--json")[1])
    assert d["lines"] == ["line47", "line48", "line49"]


def test_ac10_usage_windows(url):
    for w in ("5h", "today", "7d"):
        assert run(url, "usage", "--window", w)[0] == 0
    code, out, _ = run(url, "usage")
    assert code == 0 and "claude" in out
    assert "window=today" in SEEN[-1][0]
    assert json.loads(run(url, "usage", "--json")[1])["providers"]["claude"]["total"] == 10
    code, out, err = run(url, "usage", "--window", "3d")
    assert code == 2 and "3d" in err


def test_ac11_ready(url):
    code, out, _ = run(url, "ready", "sprint-9")
    assert code == 0 and "ready: yes" in out
    STATE["preflight"] = {"ok": False, "cycle": [1, 2, 1],
                          "readiness": {"not_ready": [{"number": 7, "missing": ["acceptance criteria"]}]}}
    code, out, _ = run(url, "ready", "sprint-9")
    assert code != 0 and "ready: no" in out and "#7 not ready" in out and "dependency cycle" in out
    code, out, _ = run(url, "ready", "sprint-9", "--json")
    d = json.loads(out)
    assert code != 0 and d["ready"] is False and d["reasons"]


@pytest.mark.parametrize("argv", [["version"], ["status"], ["board"], ["runs", "sprint-9"],
                                  ["run", "r1"], ["log", "5", "coder"], ["usage"], ["ready", "sprint-9"]])
def test_ac12_json_only_on_stdout(url, argv):
    code, out, _ = run(url, *argv, "--json")
    assert code == 0
    json.loads(out)  # whole stdout is a single JSON document


def test_ac12_json_error_is_json(url):
    code, out, _ = run(url, "run", "nope", "--json")
    assert code == 3 and json.loads(out)["code"] == 3


def test_ac13_exit_codes(url):
    assert run(url, "run", "nope")[0] == 3                       # not found
    assert run(url, "usage", "--window", "bad")[0] == 2          # bad input
    assert run(url, "bogus")[0] == 2                             # argparse error
    assert run(url, "board", env={"COMMANDER_PROJECT": ""})[0] == 2  # missing project
    assert run(url, "ready", "clash")[0] == 4                    # 409 conflict -> 4
    assert run("http://127.0.0.1:1", "status")[0] == 5           # unreachable
    STATE["caps"] = []
    code, _, err = run(url, "status")
    assert code == 6 and "capability" in err
    assert run(url, "usage")[0] == 6
    assert run(url, "runs", "sprint-9")[0] == 6


def test_ac14_15_no_live_http_marker():
    # all requests in this module go to 127.0.0.1 stub; sanity-check helper default
    assert cmdr.DEFAULT_URL == "http://localhost:8000"
