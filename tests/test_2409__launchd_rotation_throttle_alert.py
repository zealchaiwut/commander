"""Issue #2409 — launchd log rotation, crash-loop backoff/alert, prd.log writers."""
import os
import plistlib
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
SCRIPT = REPO_ROOT / "scripts" / "install_launchd.sh"
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import doctor  # noqa: E402


def _installer(tmp_path, *args):
    for n in ("claude", "gh"):
        f = tmp_path / "bin" / n
        f.parent.mkdir(exist_ok=True)
        f.write_text("#!/bin/sh\nexit 0\n")
        f.chmod(0o755)
    env = dict(os.environ, PATH=f"{tmp_path / 'bin'}:/usr/bin:/bin")
    env.pop("GH_TOKEN", None)
    env.pop("GITHUB_TOKEN", None)
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True,
                          text=True, env=env, stdin=subprocess.DEVNULL)


def test_newsyslog_rotates_stdout_and_stderr(tmp_path):
    out = _installer(tmp_path, "--print-newsyslog", "--label", "com.x.y").stdout
    rows = [ln.split() for ln in out.splitlines() if ln and not ln.startswith("#")]
    paths = {r[0] for r in rows}
    assert any(p.endswith("/com.x.y/stdout.log") for p in paths)
    assert any(p.endswith("/com.x.y/stderr.log") for p in paths)
    assert all(r[-2] == "*" and int(r[3]) > 0 and int(r[4]) > 0 for r in rows)


def test_plist_has_throttle_interval(tmp_path):
    out = _installer(tmp_path, "--print-plist").stdout
    assert plistlib.loads(out.encode())["ThrottleInterval"] == 30
    out = _installer(tmp_path, "--print-plist", "--throttle-interval", "60").stdout
    assert plistlib.loads(out.encode())["ThrottleInterval"] == 60


def test_scheduled_doctor_plist(tmp_path):
    out = _installer(tmp_path, "--print-doctor-plist", "--label", "com.x.y").stdout
    data = plistlib.loads(out.encode())
    assert data["Label"] == "com.x.y.doctor"
    assert data["StartInterval"] > 0
    assert "--alert" in data["ProgramArguments"]


def test_crash_loop_detected_and_alert_written(tmp_path):
    state = tmp_path / "s.json"
    assert doctor.check_crash_loop(state_file=state, reader=lambda _l: (10, 1)).ok
    bad = doctor.check_crash_loop(state_file=state, reader=lambda _l: (40, 1))
    assert not bad.ok and "restarted 30 times" in bad.fix
    msgs = []
    path = doctor.send_alert([bad], alert_dir=tmp_path / "al", notifier=msgs.append)
    assert path.exists() and msgs and "launchd crash loop" in msgs[0]


def test_no_crash_loop_when_stable(tmp_path):
    state = tmp_path / "s.json"
    doctor.check_crash_loop(state_file=state, reader=lambda _l: (10, 0))
    assert doctor.check_crash_loop(state_file=state, reader=lambda _l: (11, 0)).ok


def test_alert_mode_alerts_on_expired_tokens(monkeypatch):
    bad = doctor._result("claude", False, fix="expired")
    good = doctor._result("x", True)
    monkeypatch.setattr(doctor, "check_claude_cli", lambda: bad)
    monkeypatch.setattr(doctor, "check_headless_gh_token_valid", lambda: good)
    monkeypatch.setattr(doctor, "check_crash_loop", lambda **k: good)
    sent = []
    monkeypatch.setattr(doctor, "send_alert", lambda f, **k: sent.append(f))
    assert doctor.main(["--alert"]) == 1
    assert sent and sent[0][0].name == "claude"


def test_start_prd_does_not_write_prd_log_from_shell(tmp_path):
    """Shell redirect must go to prd.stdout.log, never prd.log."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "apps" / "dashboard").mkdir(parents=True)
    (repo / "venv" / "bin").mkdir(parents=True)
    (repo / "requirements.txt").write_text("")
    (repo / "scripts" / "start_prd.sh").write_text(
        (REPO_ROOT / "scripts" / "start_prd.sh").read_text())
    # python stub: start_prd.sh gates on the venv interpreter being >= 3.12 (#2402).
    for name, body in (("uvicorn", "echo SHELL_OUTPUT; sleep 3\n"), ("pip", "exit 0\n"),
                       ("python", "exit 0\n")):
        f = repo / "venv" / "bin" / name
        f.write_text("#!/bin/sh\n" + body)
        f.chmod(0o755)
    env = dict(os.environ, PORT="48409")
    dash = repo / "apps" / "dashboard"
    try:
        subprocess.run(["bash", str(repo / "scripts" / "start_prd.sh")],
                       capture_output=True, text=True, env=env, timeout=60)
        prd = dash / "prd.log"
        assert not prd.exists() or "SHELL_OUTPUT" not in prd.read_text()
        assert "SHELL_OUTPUT" in (dash / "prd.stdout.log").read_text()
    finally:
        pid = dash / "prd.pid"
        if pid.exists():
            subprocess.run(["kill", pid.read_text().strip()], capture_output=True)
