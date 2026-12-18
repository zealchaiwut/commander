"""Issue #2266 — a swallowed UAT-transition failure must surface loudly."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

_ROOT = Path(__file__).parent.parent
for _p in (str(_ROOT), str(_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from test_2230__finish_feature_uat_transition import _ff  # noqa: E402


def _sm(transition):
    return {"services.sprint_manager.state_machine": MagicMock(
        transition=transition, TicketState=MagicMock(UAT="UAT"))}


def test_failure_emits_marker_and_returns_false(capsys):
    def boom(*a, **k):
        raise RuntimeError("gh down")
    with patch.dict("sys.modules", _sm(boom)):
        assert _ff._apply_uat(7, "o/r") is False
    out = capsys.readouterr().out
    assert "FINISH_FEATURE_OUTCOME uat_transition_failed issue=7" in out
    assert "Warning" in out


def test_success_returns_true_without_marker(capsys):
    with patch.dict("sys.modules", _sm(MagicMock(return_value=True))):
        assert _ff._apply_uat(7, "o/r") is True
    assert "uat_transition_failed" not in capsys.readouterr().out


def _drive_main(monkeypatch, capsys, apply_result):
    """Run the real main() with git plumbing stubbed; return (exit_code, stdout)."""
    monkeypatch.setattr(sys, "argv", ["finish_feature.py", "--issue", "5", "--target-branch", "sprint/x"])
    monkeypatch.setattr(_ff, "_run", lambda *a, **k: "")
    monkeypatch.setattr(_ff, "_try", lambda *a, **k: (True, "abc123"))
    monkeypatch.setattr(_ff, "find_branch", lambda n: "feature/5-x")
    monkeypatch.setattr(_ff, "_baseline_check_or_exit", lambda *a, **k: None)
    monkeypatch.setattr(_ff, "_record_merge_accuracy", lambda *a, **k: None)
    monkeypatch.setattr(_ff, "_apply_uat", lambda *a, **k: apply_result)
    monkeypatch.setattr(_ff.subprocess, "run",
                        lambda *a, **k: MagicMock(returncode=0, stdout="", stderr=""))
    code = 0
    try:
        _ff.main()
    except SystemExit as e:
        code = e.code or 0
    return code, capsys.readouterr().out


def test_main_exits_1_after_merged_marker_when_uat_fails(monkeypatch, capsys):
    code, out = _drive_main(monkeypatch, capsys, False)
    assert code == 1
    assert "FINISH_FEATURE_OUTCOME merged sha=abc123" in out


def test_main_exits_0_when_uat_succeeds(monkeypatch, capsys):
    code, out = _drive_main(monkeypatch, capsys, True)
    assert code == 0
    assert "FINISH_FEATURE_OUTCOME merged" in out


def test_dispatch_verifies_by_labels_not_finish_feature_exit():
    """Dispatch decides tester success from labels: stuck-on-SIT fails, UAT passes."""
    from services.sprint_manager.ticket_verify import ticket_advanced
    assert ticket_advanced(["SIT"], "tester")[0] is False
    assert ticket_advanced(["UAT"], "tester")[0] is True
