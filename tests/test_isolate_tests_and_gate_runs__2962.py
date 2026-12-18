"""Issue #2962: tests and gate runners must ignore the operator auth/runtime env."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

import operator_env
from operator_env import OPERATOR_ENV_VARS, scrubbed_env, scrub_os_environ

ROOT = Path(__file__).resolve().parent.parent
AUTH_ENV = {"COMMANDER_API_TOKEN": "x", "COMMANDER_REQUIRE_TOKEN": "1"}

SAMPLE = {
    "COMMANDER_API_TOKEN": "t", "COMMANDER_REQUIRE_TOKEN": "1",
    "COMMANDER_REQUIRE_READ_TOKEN": "1", "ENVIRONMENT": "prod",
    "COMMANDER_ALLOWED_HOSTS": "a", "COMMANDER_CLAUDE_BIN": "b",
    "COMMANDER_AGENT_MODEL": "m", "COMMANDER_REPORT_PATH": "p",
    "COMMANDER_BACKUP_REPO": "r", "COMMANDER_BASELINE_TIMEOUT": "1",
    "COMMANDER_DISPATCH_FOO": "1", "COMMANDER_SKIP_BAR": "1",
}


def test_ac1_scrub_removes_all_listed_vars_and_keeps_others(monkeypatch):
    for k, v in SAMPLE.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("PATH_KEEP_2962", "keep")
    removed = scrub_os_environ()
    assert set(SAMPLE) <= set(removed)
    for k in SAMPLE:
        assert k not in os.environ
    assert os.environ["PATH_KEEP_2962"] == "keep"


def test_ac1_single_constant_and_autouse_session_fixture_wired():
    assert isinstance(OPERATOR_ENV_VARS, tuple)
    import gh_write_guard
    fx = gh_write_guard._scrub_operator_env
    assert fx is not None  # exposed to both conftests via import
    # Operator env is absent in this very session (fixture/import-time scrub ran).
    assert "COMMANDER_API_TOKEN" not in os.environ


def test_ac2_run_pytest_scrubs_child_env(monkeypatch, tmp_path):
    from services.sprint_manager import pytest_runner
    for k, v in SAMPLE.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("HOME_KEEP_2962", "h")
    captured = {}

    def fake_run(cmd, **kw):
        captured["env"] = kw.get("env")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **kw: (_ for _ in ()).throw(
        _Captured(kw.get("env"))))
    try:
        pytest_runner.run_pytest(["--collect-only"], cwd=tmp_path, timeout=5)
    except _Captured as c:
        captured["env"] = c.env
    env = captured["env"]
    assert env is not None
    for k in SAMPLE:
        assert k not in env
    assert env["HOME_KEEP_2962"] == "h"
    assert "PATH" in env


class _Captured(Exception):
    def __init__(self, env):
        self.env = env


def test_ac2_explicit_env_override_still_applies(monkeypatch, tmp_path):
    from services.sprint_manager import pytest_runner
    seen = {}
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **kw: (_ for _ in ()).throw(
        _Captured(kw.get("env"))))
    try:
        pytest_runner.run_pytest(["x"], cwd=tmp_path, timeout=5,
                                 env={"COMMANDER_API_TOKEN": "explicit"})
    except _Captured as c:
        seen["env"] = c.env
    assert seen["env"]["COMMANDER_API_TOKEN"] == "explicit"


def test_ac3_tests_pass_with_prd_auth_env_in_parent():
    env = dict(os.environ)
    env.update(AUTH_ENV)
    target = "tests/test_cap_concurrent_ica_agent_sessions_with_a__2486.py::test_ac1_setting_schema_and_validation"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider",
         target, "tests/test_639__settings_rest_api.py", "-x"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-1000:]


def test_ac4_results_identical_with_and_without_auth_env():
    files = ["tests/test_639__settings_rest_api.py", "tests/test_2414__security_hardening.py"]

    def run(extra):
        env = dict(os.environ)
        for k in AUTH_ENV:
            env.pop(k, None)
        env.update(extra)
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=no", "-p", "no:cacheprovider", *files],
                           cwd=ROOT, env=env, capture_output=True, text=True, timeout=900)
        return p.stdout.strip().splitlines()[-1].rsplit(" in ", 1)[0]

    assert run({}) == run(AUTH_ENV)
