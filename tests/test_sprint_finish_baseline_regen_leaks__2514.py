"""AC tests for issue #2514: sprint-finish baseline regen. No live HTTP/processes."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

from services.sprint_manager import merge_baseline as mb  # noqa: E402
from services.sprint_manager import dispatch_runner as dr  # noqa: E402


_REAL_IS_TRACKED = mb._is_tracked


class Spy:
    def __init__(self, pid=0):
        self.calls = []
        self.pid = pid

    def __call__(self, argv, **kw):
        self.calls.append((list(argv), kw))
        return SimpleNamespace(pid=self.pid)


def _project(tmp_path, with_baseline=True, tracked=False, pytest_args=None):
    root = tmp_path / "proj"
    (root / ".commander").mkdir(parents=True)
    coder = tmp_path / "proj-coder"
    coder.mkdir()
    if with_baseline and pytest_args:
        bdir = root / ".commander" / "baselines"
        bdir.mkdir()
        (bdir / "o-r.json").write_text(json.dumps({
            "project": "o/r", "failed": 1, "passed": 2,
            "failed_test_ids": [], "recorded_from_ref": "x",
            "pytest_args": pytest_args,
        }))
    return root, coder


@pytest.fixture
def cfg(monkeypatch, tmp_path):
    def _apply(coder):
        c = SimpleNamespace(coder_worktree=coder)
        monkeypatch.setattr(dr, "load_project_config", lambda root: c)
        monkeypatch.setattr(dr, "resolve_test_python", lambda c_: "/proj/venv/bin/python")
    return _apply


@pytest.fixture(autouse=True)
def _no_track(monkeypatch):
    monkeypatch.delenv("COMMANDER_BASELINE_AUTO_RECORD", raising=False)
    monkeypatch.setattr(mb, "_is_tracked", lambda p: False)


def test_ac1_default_launcher_never_starts_real_process(monkeypatch, tmp_path, cfg):
    root, coder = _project(tmp_path)
    cfg(coder)
    real = []
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: real.append(a) or SimpleNamespace(pid=1))
    assert mb.regenerate_baseline_after_sprint_merge("o/r", root) is False
    assert real == []


def test_ac1_conftest_fixture_sets_guard():
    import os
    assert os.environ.get("COMMANDER_BASELINE_NO_REAL_POPEN") == "1"
    with pytest.raises(RuntimeError):
        mb._launch(["true"])


def test_ac2_argv_targets_project(tmp_path, cfg):
    root, coder = _project(tmp_path, pytest_args="tests/unit -q")
    cfg(coder)
    spy = Spy(pid=0)
    assert mb.regenerate_baseline_after_sprint_merge("o/r", root, popen=spy) is True
    argv, kw = spy.calls[0]
    assert "record_test_baseline.py" in argv[1]
    assert argv[argv.index("--repo-root") + 1] == str(coder)
    assert argv[argv.index("--python") + 1] == "/proj/venv/bin/python"
    assert argv[argv.index("--commander-dir") + 1] == str(root / ".commander")
    assert argv[argv.index("--pytest-args") + 1] == "tests/unit -q"
    assert kw.get("start_new_session") is True
    assert argv[argv.index("--timeout") + 1] == str(mb.REGEN_TIMEOUT_SECONDS)


def test_ac2_commander_without_baseline_omits_pytest_args(tmp_path, cfg):
    root, coder = _project(tmp_path)
    cfg(coder)
    spy = Spy()
    mb.regenerate_baseline_after_sprint_merge("zealchaiwut/commander", root, popen=spy)
    assert "--pytest-args" not in spy.calls[0][0]


def test_ac3_env_has_agent_vars(monkeypatch, tmp_path, cfg):
    monkeypatch.setenv("COMMANDER_CLAUDE_BIN", "claude-ica")
    monkeypatch.setenv("COMMANDER_AGENT_MODEL", "claude-x")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    root, coder = _project(tmp_path)
    cfg(coder)
    spy = Spy()
    mb.regenerate_baseline_after_sprint_merge("o/r", root, popen=spy)
    env = spy.calls[0][1]["env"]
    assert env["COMMANDER_CLAUDE_BIN"] == "claude-ica"
    assert env["COMMANDER_AGENT_MODEL"] == "claude-x"
    assert "ANTHROPIC_API_KEY" not in env


def test_ac4_tracked_baseline_goes_to_sidecar(monkeypatch, tmp_path, cfg):
    root, coder = _project(tmp_path)
    cfg(coder)
    monkeypatch.setattr(mb, "_is_tracked", lambda p: True)
    spy = Spy()
    assert mb.regenerate_baseline_after_sprint_merge("o/r", root, popen=spy)
    argv, _ = spy.calls[0]
    assert argv[argv.index("--commander-dir") + 1] == str(root / ".commander" / "pending")


def test_ac4_is_tracked_real_git(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    t, u = tmp_path / "t.json", tmp_path / "u.json"
    t.write_text("{}"); u.write_text("{}")
    subprocess.run(["git", "-C", str(tmp_path), "add", "t.json"], check=True)
    assert _REAL_IS_TRACKED(t) is True
    assert _REAL_IS_TRACKED(u) is False


def test_ac5_lock_one_regen_per_repo_and_health_listing(tmp_path, cfg):
    import os
    root, coder = _project(tmp_path)
    cfg(coder)
    spy = Spy(pid=os.getpid())  # alive pid
    assert mb.regenerate_baseline_after_sprint_merge("o/r", root, popen=spy) is True
    assert mb.regenerate_baseline_after_sprint_merge("o/r", root, popen=spy) is False
    assert len(spy.calls) == 1
    active = mb.active_baseline_regens()
    assert [a["repo"] for a in active] == ["o/r"]
    assert active[0]["pid"] == os.getpid()


def test_ac5_stale_lock_is_cleared_and_not_listed(tmp_path, cfg):
    root, coder = _project(tmp_path)
    cfg(coder)
    d = mb._regen_registry_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / "o-r.json").write_text(json.dumps({
        "repo": "o/r", "pid": 999999999, "started_epoch": time.time(), "timeout": 1800}))
    assert mb.active_baseline_regens() == []
    spy = Spy()
    assert mb.regenerate_baseline_after_sprint_merge("o/r", root, popen=spy) is True


def test_ac5_health_endpoint_lists_regens(monkeypatch):
    from services.sprint_manager import merge_baseline
    monkeypatch.setattr(merge_baseline, "active_baseline_regens",
                        lambda: [{"repo": "o/r", "pid": 5}])
    from apps.dashboard.routers import system_service as ss
    assert ss._baseline_regens() == [{"repo": "o/r", "pid": 5}]


def test_opt_out_env(monkeypatch, tmp_path):
    monkeypatch.setenv("COMMANDER_BASELINE_AUTO_RECORD", "0")
    spy = Spy()
    assert mb.regenerate_baseline_after_sprint_merge("o/r", tmp_path, popen=spy) is False
    assert spy.calls == []
