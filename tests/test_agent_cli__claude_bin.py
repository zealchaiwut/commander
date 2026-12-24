"""Agent CLI selection: COMMANDER_CLAUDE_BIN / COMMANDER_AGENT_MODEL.

Production runs agents through a `claude-ica` wrapper instead of the bare
`claude` CLI. These tests run the real spawn path (`default_spawn`) with
`subprocess.Popen` patched at the boundary and assert the argv and env it
would have executed.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from services.sprint_manager import agent_cli, dispatch_runner  # noqa: E402

OK = json.dumps({"type": "result", "is_error": False, "subtype": "success", "result": "done"})


class _FakeProc:
    """Minimal Popen stand-in for what default_spawn uses (#2415)."""

    pid = 424242
    returncode = 0

    def __init__(self):
        self.stdin = io.StringIO()  # the prompt goes here, not on the command line (#3079)

    def communicate(self, timeout=None):
        return OK, ""

    def wait(self, timeout=None):
        return self.returncode


def _spawn(tmp_path, model=None, monkeypatch=None):
    # No `gh auth token` subprocess and no wait for an ICA slot (#2913).
    if monkeypatch is not None:
        monkeypatch.setenv("GH_TOKEN", "ghp_test")
        monkeypatch.setenv("COMMANDER_LLM_PROVIDER", "anthropic")
    calls = []

    def fake_popen(cmd, **kwargs):
        calls.append((cmd, kwargs["env"]))
        return _FakeProc()

    with patch.object(dispatch_runner.subprocess, "Popen", side_effect=fake_popen):
        ok, detail = dispatch_runner.default_spawn(
            "coder", 80, "owner/repo", cwd=tmp_path,
            baseline_note="n/a", prompt="do it", model=model,
        )
    assert ok, detail
    assert len(calls) == 1
    return calls[0]


def test_default_bin_is_claude(monkeypatch):
    monkeypatch.delenv("COMMANDER_CLAUDE_BIN", raising=False)
    assert agent_cli.claude_bin() == "claude"


def test_blank_bin_falls_back_to_claude(monkeypatch):
    monkeypatch.setenv("COMMANDER_CLAUDE_BIN", "   ")
    assert agent_cli.claude_bin() == "claude"


def test_dispatch_spawns_configured_bin(monkeypatch, tmp_path):
    monkeypatch.setenv("COMMANDER_CLAUDE_BIN", "claude-ica")
    monkeypatch.delenv("COMMANDER_AGENT_MODEL", raising=False)
    cmd, _ = _spawn(tmp_path, model="claude-sonnet-4-6", monkeypatch=monkeypatch)
    assert cmd[0] == "claude-ica"
    assert cmd[cmd.index("--model") + 1] == "claude-sonnet-4-6"


def test_agent_model_override_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("COMMANDER_AGENT_MODEL", "claude-sonnet-4-6")
    cmd, _ = _spawn(tmp_path, model="claude-haiku-4-5", monkeypatch=monkeypatch)
    assert cmd[cmd.index("--model") + 1] == "claude-sonnet-4-6"


def test_agent_env_strips_api_key_and_keeps_parent_untouched(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-unfunded")
    _, env = _spawn(tmp_path, monkeypatch=monkeypatch)
    assert "ANTHROPIC_API_KEY" not in env
    assert env["CLAUDE_AGENT_ROLE"] == "coder"
    assert env["CLAUDE_AGENT_ISSUE"] == "80"
    assert env["GH_TOKEN"] == "ghp_test"
    import os
    assert os.environ["ANTHROPIC_API_KEY"] == "sk-unfunded"


def test_missing_bin_reports_its_name(monkeypatch, tmp_path):
    monkeypatch.setenv("COMMANDER_CLAUDE_BIN", "claude-ica")
    monkeypatch.setenv("GH_TOKEN", "ghp_test")
    monkeypatch.setenv("COMMANDER_LLM_PROVIDER", "anthropic")
    with patch.object(dispatch_runner.subprocess, "Popen", side_effect=FileNotFoundError):
        ok, detail = dispatch_runner.default_spawn(
            "coder", 80, "owner/repo", cwd=tmp_path,
            baseline_note="n/a", prompt="do it",
        )
    assert not ok
    assert "claude-ica" in detail


def test_no_proxy_routing_env_is_injected(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    _, env = _spawn(tmp_path, monkeypatch=monkeypatch)
    for key in ("ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS", "CCPROXY_PROFILE"):
        assert key not in env
