"""Issue #3112: automatic baseline recording obeys COMMANDER_BASELINE_AUTO_RECORD.

Fake recorder / fake popen only; no test suite is started.
"""
from __future__ import annotations

import logging
import types
from pathlib import Path

import pytest

import services.sprint_manager.baseline_recorder as br
import services.sprint_manager.dispatch_runner as dr
import services.sprint_manager.merge_baseline as mb

REPO = "o/r"
VAR = "COMMANDER_BASELINE_AUTO_RECORD"


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv(VAR, raising=False)


def _set(monkeypatch, val):
    if val is None:
        monkeypatch.delenv(VAR, raising=False)
    else:
        monkeypatch.setenv(VAR, val)


def _schedule(tmp_path):
    rec = []
    started = br.schedule_post_merge_baseline(
        repo=REPO, project_root=tmp_path, commander_dir=tmp_path,
        running_fn=lambda r, p: False,
        record_fn=lambda **kw: rec.append(kw) or (None, "x"), background=False)
    return started, rec


def _regen(tmp_path, monkeypatch):
    coder = tmp_path / "coder"
    coder.mkdir(exist_ok=True)
    (tmp_path / ".commander").mkdir(exist_ok=True)
    monkeypatch.setattr(dr, "load_project_config",
                        lambda root: types.SimpleNamespace(coder_worktree=coder))
    monkeypatch.setattr(dr, "resolve_test_python", lambda c: "/py")
    monkeypatch.setattr(mb, "_is_tracked", lambda p: False)
    calls = []
    ok = mb.regenerate_baseline_after_sprint_merge(
        REPO, tmp_path, popen=lambda argv, **kw: calls.append(argv) or types.SimpleNamespace(pid=0))
    return ok, calls


@pytest.mark.parametrize("val", ["0", "false", "no", "FALSE", " No "])
def test_ac1_schedule_off_starts_nothing_and_logs(tmp_path, monkeypatch, caplog, val):
    _set(monkeypatch, val)
    with caplog.at_level(logging.INFO):
        started, rec = _schedule(tmp_path)
    assert started is False and rec == []
    msgs = [r.getMessage() for r in caplog.records if "AUTO_RECORD" in r.getMessage()]
    assert len(msgs) == 1 and "off" in msgs[0]


@pytest.mark.parametrize("val", [None, "1", "true", "yes"])
def test_ac3_schedule_on_or_missing_records(tmp_path, monkeypatch, val):
    _set(monkeypatch, val)
    monkeypatch.setattr(mb, "load_baseline", lambda *a, **k: None)
    started, rec = _schedule(tmp_path)
    assert started is True and len(rec) == 1 and rec[0]["repo"] == REPO


@pytest.mark.parametrize("val,expected", [
    ("0", False), ("false", False), ("no", False), ("No", False),
    ("1", True), ("true", True), (None, True), ("", True),
])
def test_ac2_one_shared_function(monkeypatch, val, expected):
    _set(monkeypatch, val)
    assert mb.auto_record_enabled() is expected


def test_ac2_both_callers_follow_shared_function(tmp_path, monkeypatch):
    """Flip only the shared function: both callers must follow it."""
    monkeypatch.setattr(mb, "auto_record_enabled", lambda: False)
    started, rec = _schedule(tmp_path)
    ok, calls = _regen(tmp_path, monkeypatch)
    assert started is False and ok is False and rec == [] and calls == []


@pytest.mark.parametrize("val", ["0", "false", "no"])
def test_ac1_regen_off_launches_nothing(tmp_path, monkeypatch, val):
    _set(monkeypatch, val)
    ok, calls = _regen(tmp_path, monkeypatch)
    assert ok is False and calls == []


@pytest.mark.parametrize("val", [None, "1"])
def test_ac3_regen_on_or_missing_launches(tmp_path, monkeypatch, val):
    _set(monkeypatch, val)
    ok, calls = _regen(tmp_path, monkeypatch)
    assert ok is True and len(calls) == 1


def _gate(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_BASELINE_CHECK", "1")
    (tmp_path / ".commander").mkdir(exist_ok=True)
    (tmp_path / "wt").mkdir(exist_ok=True)
    monkeypatch.setattr(mb, "load_baseline", lambda *a, **k: None)
    rec = []
    monkeypatch.setattr(br, "record_baseline_from_ref",
                        lambda **kw: rec.append(kw) or (None, "fake recorder: not saved"))
    ok, msg = dr._gate_sprint_pr(sprint_branch="sprint/sprint-9", repo=REPO, cwd=tmp_path / "wt")
    return ok, msg, rec


def test_ac4_sprint_end_off_no_baseline_refuses_with_manual_hint(tmp_path, monkeypatch):
    _set(monkeypatch, "0")
    ok, msg, rec = _gate(tmp_path, monkeypatch)
    assert ok is False and rec == []
    assert "scripts/record_test_baseline.py" in msg and REPO in msg


def test_ac4_sprint_end_on_missing_baseline_records(tmp_path, monkeypatch):
    _set(monkeypatch, None)
    ok, msg, rec = _gate(tmp_path, monkeypatch)
    assert len(rec) == 1 and rec[0]["repo"] == REPO


def test_ac5_manual_recording_ignores_switch(tmp_path, monkeypatch):
    """record_baseline_from_ref (used by the manual script) never reads the switch."""
    _set(monkeypatch, "0")
    import subprocess
    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: types.SimpleNamespace(returncode=1, stdout="", stderr="boom"))
    baseline, msg = br.record_baseline_from_ref(repo=REPO, cwd=tmp_path, commander_dir=tmp_path)
    # reached the worktree step (not short-circuited by the switch)
    assert baseline is None and "worktree" in msg


def test_ac5_manual_script_does_not_use_switch():
    import importlib.util, sys
    path = Path(__file__).resolve().parent.parent / "scripts" / "record_test_baseline.py"
    spec = importlib.util.spec_from_file_location("rtb3112", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert not hasattr(mod, "auto_record_enabled")
