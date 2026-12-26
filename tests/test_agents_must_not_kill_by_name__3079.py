"""#3079: agents must not stop processes by name."""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "hooks" / "block_kill_by_name.py"
sys.path.insert(0, str(ROOT))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402
from services.sprint_manager.agent_cli import kill_guard_args  # noqa: E402


def run_hook(command, tool="Bash"):
    p = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps({"tool_name": tool, "tool_input": {"command": command}}),
        capture_output=True, text=True, timeout=30)
    return p.returncode, p.stderr


@pytest.mark.parametrize("cmd", [
    'pkill -f "pytest tests"',
    "killall python3",
    "cd x && pkill pytest",
    "kill $(pgrep -f pytest)",
    "kill -9 `pgrep pytest`",
    "pgrep -f pytest | xargs kill",
    "ps aux | grep pytest | awk '{print $2}' | xargs kill -9",
    "sudo pkill -f uvicorn",
])
def test_ac1_kill_by_name_is_refused_with_guidance(cmd):
    rc, err = run_hook(cmd)
    assert rc == 2
    assert "$!" in err and "pid" in err and "task id" in err


@pytest.mark.parametrize("cmd", [
    "sleep 100 & pid=$!; kill $pid",
    "kill 12345",
    "kill -TERM 4242",
    "pytest tests/ -q",
    "git log --grep kill",
])
def test_ac2_kill_by_pid_and_ordinary_commands_allowed(cmd):
    assert run_hook(cmd)[0] == 0


def test_ac2_non_bash_tools_and_garbage_allowed():
    assert run_hook("pkill x", tool="Read")[0] == 0
    p = subprocess.run([sys.executable, str(HOOK)], input="not json",
                       capture_output=True, text=True, timeout=30)
    assert p.returncode == 0


def test_ac3_guard_installed_for_every_agent_spawn(tmp_path, monkeypatch):
    """Coder/tester (dispatch), fixer, estimator, reviewer all pass --settings hook."""
    rec = tmp_path / "rec.jsonl"
    fake = tmp_path / "fakeclaude"
    fake.write_text(
        "#!%s\nimport sys,json\nsys.stdout.write('')\n"
        "open(%r,'a').write(json.dumps({'argv':sys.argv[1:],'stdin':sys.stdin.read()})+'\\n')\n"
        "print(json.dumps({'type':'result','subtype':'success','is_error':False,'result':'{}'}))\n"
        % (sys.executable, str(rec)))
    fake.chmod(0o755)
    monkeypatch.setenv("COMMANDER_CLAUDE_BIN", str(fake))

    from services.sprint_manager.repair import fixer
    fixer.default_agent("FIXER-PROMPT-XYZ", repo_path=str(tmp_path))

    import scripts.sprint_estimator as se
    se._spawn_estimator_agent("[]", "o/r", "sprint-1", tmp_path)
    import scripts.sprint_review as sr
    sr._spawn_preflight_agent("[]", "o/r", "sprint-1")

    for step in ("coder", "tester", "reviewer", "documentor"):
        ok, _ = dr._spawn_agent(step, 1, "o/r", cwd=tmp_path, baseline_note="",
                                prompt="DISPATCH-PROMPT-" + step)
    lines = [json.loads(l) for l in rec.read_text().splitlines()]
    assert len(lines) >= 5
    for l in lines:
        assert "--settings" in l["argv"]
        s = json.loads(l["argv"][l["argv"].index("--settings") + 1])
        assert "block_kill_by_name.py" in s["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        assert s["hooks"]["PreToolUse"][0]["matcher"] == "Bash"


def test_ac4_prompt_on_stdin_not_in_command_line(tmp_path, monkeypatch):
    rec = tmp_path / "rec.jsonl"
    fake = tmp_path / "fakeclaude"
    fake.write_text(
        "#!%s\nimport sys,json,subprocess,os\n"
        "ps=subprocess.run(['ps','-p',str(os.getpid()),'-o','command='],capture_output=True,text=True).stdout\n"
        "open(%r,'a').write(json.dumps({'ps':ps,'argv':sys.argv[1:],'stdin':sys.stdin.read()}))\n"
        "print('{\"type\":\"result\",\"is_error\":false,\"result\":\"ok\"}')\n"
        % (sys.executable, str(rec)))
    fake.chmod(0o755)
    monkeypatch.setenv("COMMANDER_CLAUDE_BIN", str(fake))
    dr._spawn_agent("coder", 7, "o/r", cwd=tmp_path, baseline_note="",
                    prompt="UNIQUE-PROMPT-pytest tests/ please")
    got = json.loads(rec.read_text())
    assert "UNIQUE-PROMPT" in got["stdin"]
    assert "UNIQUE-PROMPT" not in got["ps"]
    assert not any("UNIQUE-PROMPT" in a for a in got["argv"])
    assert "pytest tests/" not in got["ps"]


def test_ac5_preamble_states_rule_in_one_line():
    lines = [l for l in dr.AGENT_PREAMBLE.splitlines() if "pkill" in l]
    assert len(lines) == 1
    assert "killall" in lines[0] and "pid" in lines[0]


@pytest.mark.parametrize("rc", [-15, 143])
def test_ac6_external_signal_outcome(rc):
    ok, detail = dr.judge_agent_result(rc, "", "")
    assert not ok
    assert detail.startswith("stopped from outside (signal 15)")
    assert "agent exited" not in detail


def test_ac6_ordinary_failure_unchanged():
    ok, detail = dr.judge_agent_result(1, "", "boom")
    assert not ok and detail.startswith("agent exited 1")


def test_ac6_external_stop_retried_once(monkeypatch):
    calls = []
    def fake(step, issue, repo, **kw):
        calls.append(1)
        return False, "stopped from outside (signal 15): x"
    monkeypatch.setattr(dr, "_spawn_agent", fake)
    ok, detail = dr.default_spawn("coder", 1, "o/r", cwd=Path("."), baseline_note="", prompt="p")
    assert not ok and len(calls) == 2


def test_ac6_retry_recovers_and_ordinary_failure_not_retried(monkeypatch):
    seq = iter([(False, "stopped from outside (signal 15): x"), (True, "ok")])
    monkeypatch.setattr(dr, "_spawn_agent", lambda *a, **k: next(seq))
    assert dr.default_spawn("coder", 1, "o/r", cwd=Path("."), baseline_note="", prompt="p")[0]
    calls = []
    monkeypatch.setattr(dr, "_spawn_agent", lambda *a, **k: (calls.append(1), (False, "agent exited 1: x"))[1])
    dr.default_spawn("coder", 1, "o/r", cwd=Path("."), baseline_note="", prompt="p")
    assert len(calls) == 1


def test_ac7_refused_kill_in_first_agent_leaves_second_running(tmp_path):
    """Two stand-in agents; the first tries pkill by name and is refused."""
    code = "import time; time.sleep(60)"
    a = subprocess.Popen([sys.executable, "-c", code, "FAKE-AGENT-A-3079"])
    b = subprocess.Popen([sys.executable, "-c", code, "FAKE-AGENT-B-3079"])
    try:
        rc, _ = run_hook("pkill -f FAKE-AGENT")
        assert rc == 2  # refused, nothing executed
        time.sleep(0.3)
        assert a.poll() is None and b.poll() is None
        # By pid is allowed and only hits its target.
        assert run_hook(f"kill {a.pid}")[0] == 0
        os.kill(a.pid, signal.SIGTERM)
        a.wait(timeout=10)
        assert b.poll() is None
    finally:
        for p in (a, b):
            if p.poll() is None:
                p.kill()
            p.wait()
