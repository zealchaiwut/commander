"""AC tests for #2913: agent GH_TOKEN, dispatch token check, Commander-applied labels."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

from services.sprint_manager import agent_cli
from services.sprint_manager.ticket_verify import verify_step


def _clear(monkeypatch):
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)


def test_agent_env_contains_gh_token_from_environment(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("GITHUB_TOKEN", "tok-abc")
    assert agent_cli.agent_env()["GH_TOKEN"] == "tok-abc"


def test_agent_env_falls_back_to_gh_auth_token(monkeypatch):
    _clear(monkeypatch)
    import subprocess

    monkeypatch.setattr(
        subprocess, "run",
        lambda *a, **k: SimpleNamespace(returncode=0, stdout="tok-from-gh\n", stderr=""),
    )
    assert agent_cli.agent_env()["GH_TOKEN"] == "tok-from-gh"


def _runner(returncode=0, stdout="", stderr=""):
    calls = []

    def run(cmd, **kw):
        calls.append((cmd, kw))
        return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)

    run.calls = calls
    return run


def test_check_passes_with_push_permission(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "t")
    run = _runner(stdout=json.dumps({"push": True}))
    ok, msg = agent_cli.check_gh_token("o/r", runner=run)
    assert ok and msg == ""
    assert run.calls[0][1]["env"]["GH_TOKEN"] == "t"


def test_check_fails_without_write_scope(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "t")
    ok, msg = agent_cli.check_gh_token("o/r", runner=_runner(stdout=json.dumps({"pull": True})))
    assert not ok and "lacks issue-edit scope" in msg


def test_check_fails_when_no_token(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setattr(agent_cli, "resolve_gh_token", lambda: "")
    ok, msg = agent_cli.check_gh_token("o/r", runner=_runner())
    assert not ok and "No GitHub token" in msg


def test_check_fails_when_api_errors(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "t")
    ok, msg = agent_cli.check_gh_token("o/r", runner=_runner(returncode=1, stderr="401 Bad credentials"))
    assert not ok and "401" in msg


def test_dispatch_refused_with_message_when_token_check_fails(tmp_path, monkeypatch):
    import routers.sprints as rs
    import services.sprint_manager.dispatch_runner as dr
    from fastapi import HTTPException

    monkeypatch.setattr(rs, "_commander_repo_root", lambda: tmp_path)
    monkeypatch.setattr(dr, "load_project_config", lambda cwd: SimpleNamespace(repo_name="o/r"))
    monkeypatch.setattr(rs, "_reuse_or_refuse_active", lambda *a, **k: None)
    monkeypatch.setattr(agent_cli, "check_gh_token", lambda repo, **k: (False, "token cannot edit issues"))

    def boom(*a, **k):
        raise AssertionError("must not start a run")

    monkeypatch.setattr(dr, "start_run", boom)
    with pytest.raises(HTTPException) as ei:
        rs.dispatch_sprint("sprint-1", rs.SprintDispatchBody(tickets=[1], repo="o/r"), None)
    assert ei.value.status_code == 400
    assert "token cannot edit issues" in ei.value.detail


@pytest.mark.parametrize("step,before,after", [
    ("coder", ["in-progress"], ["SIT"]),
    ("tester", ["SIT"], ["UAT"]),
])
def test_commander_applies_missing_label(step, before, after):
    state = {"labels": list(before)}
    applied = []

    def apply(issue, st, repo):
        applied.append((issue, st))
        state["labels"] = list(after)

    ok, why = verify_step(
        step=step, issue=5, repo="o/r", report="done",
        fetch_labels=lambda i, r: state["labels"],
        fetch_open_pr=lambda i, r: None, apply_label=apply,
    )
    assert ok, why
    assert applied == [(5, step)]


def test_label_not_applied_when_already_present():
    applied = []
    ok, _ = verify_step(
        step="coder", issue=5, repo="o/r", report="done",
        fetch_labels=lambda i, r: ["SIT"], apply_label=lambda *a: applied.append(a),
    )
    assert ok and applied == []


def test_tester_with_open_pr_not_labelled():
    applied = []
    ok, _ = verify_step(
        step="tester", issue=5, repo="o/r", report="done",
        fetch_labels=lambda i, r: ["SIT"], fetch_open_pr=lambda i, r: 77,
        apply_label=lambda *a: applied.append(a),
    )
    assert not ok and applied == []


def test_apply_failure_reported():
    def apply(*a):
        raise RuntimeError("403")

    ok, why = verify_step(
        step="coder", issue=5, repo="o/r", report="done",
        fetch_labels=lambda i, r: ["in-progress"], apply_label=apply,
    )
    assert not ok and "could not apply the label" in why
