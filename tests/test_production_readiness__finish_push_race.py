"""finish_feature: a rejected push is retried once, then rolled back."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "apps" / "dashboard"), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_spec = importlib.util.spec_from_file_location("ff_push_race", ROOT / "scripts" / "finish_feature.py")
ff = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ff)


def _setup(monkeypatch, push_results):
    calls = []
    pushes = iter(push_results)

    def fake_try(*cmd):
        calls.append(cmd)
        if cmd[:2] == ("git", "push") and "--delete" not in cmd:
            return next(pushes), ""
        if cmd[:3] == ("git", "rev-parse", "HEAD"):
            return True, "abc123"
        return True, ""

    class _R:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(ff, "_try", fake_try)
    monkeypatch.setattr(ff, "_run", lambda *c: "")
    monkeypatch.setattr(ff, "find_branch", lambda n: "feature/9-x")
    monkeypatch.setattr(ff, "_baseline_check_or_exit", lambda *a, **k: None)
    monkeypatch.setattr(ff, "_record_merge_accuracy", lambda *a, **k: None)
    monkeypatch.setattr(ff, "_apply_uat_if_manual", lambda *a, **k: None)
    monkeypatch.setattr(ff.subprocess, "run", lambda *a, **k: _R())
    monkeypatch.setattr(ff.sprint_branch, "detect_sprint_branch_for_issue", lambda *a, **k: None)
    comments = []
    monkeypatch.setattr(ff.github_client, "add_comment", lambda n, b, repo_name=None: comments.append(b))
    monkeypatch.setattr(sys, "argv", ["finish_feature.py", "--issue", "9"])
    monkeypatch.delenv("COMMANDER_MERGE_TARGET", raising=False)
    return calls, comments


def test_push_retried_once_then_succeeds(monkeypatch):
    calls, _ = _setup(monkeypatch, [False, True])
    ff.main()
    assert ("git", "pull", "--no-rebase", "--no-edit", "origin", "develop") in calls
    assert not any(c[:3] == ("git", "reset", "--hard") for c in calls)


def test_push_failure_rolls_back_merge_and_exits(monkeypatch):
    calls, comments = _setup(monkeypatch, [False, False])
    with pytest.raises(SystemExit) as e:
        ff.main()
    assert e.value.code == 1
    assert ("git", "reset", "--hard", "abc123^1") in calls
    assert any("rolled back" in c for c in comments)
