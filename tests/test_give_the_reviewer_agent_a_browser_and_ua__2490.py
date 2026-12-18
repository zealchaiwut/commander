"""Behavioral tests for issue #2490 — reviewer gets UAT env + browser flag."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import services.sprint_manager.dispatch_runner as dr  # noqa: E402
from services.sprint_manager import agent_browser_runner  # noqa: E402
from services.sprint_manager.dispatch_runner import DispatchRun, execute_run  # noqa: E402


def _run():
    return DispatchRun(run_id="r2490", sprint_label="sprint-1033", tickets=[1],
                       repo="owner/repo", sprint_branch="sprint/sprint-1033")


def _exec(tmp_path, monkeypatch, reviewer_detail="ok", env=None):
    # #2959: no 'Reviewer complete:' line fails the step unless soft-fail is on.
    monkeypatch.setenv("COMMANDER_REVIEW_SOFT_FAIL", "1")
    monkeypatch.setattr(dr, "_open_sprint_pr", lambda run, *, cwd: 1)
    monkeypatch.setattr(dr, "reviewer_env", lambda repo: env or {"AGENT_BROWSER": "1"})
    calls = {}

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        calls[step] = kw
        return True, (reviewer_detail if step == "reviewer" else "ok")

    run = execute_run(_run(), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    return run, calls


def test_ac1_reviewer_spawn_gets_uat_env(tmp_path, monkeypatch):
    env = {"AGENT_BROWSER": "1", "UAT_BASE_URL": "http://localhost:8001",
           "UAT_DEPLOYED_SHA": "abc123"}
    run, calls = _exec(tmp_path, monkeypatch, env=env)
    # #2959 adds REPO/SPRINT_*/BASE_REF/HEAD_REF; the UAT env must still be there.
    assert env.items() <= calls["reviewer"]["extra_env"].items()
    assert "extra_env" not in calls["coder"] and "extra_env" not in calls["documentor"]


def test_ac1_uat_deploy_info_reads_sha_and_url(tmp_path, monkeypatch):
    from services.sprint_manager import deploy_actions, settings_repo
    monkeypatch.setattr(settings_repo, "get_setting_scoped", lambda *a, **k: {
        "environments": {"uat": {"host": "local", "port": 8001, "working_dir": str(tmp_path)}}})
    monkeypatch.setattr(deploy_actions, "get_env_entry",
                        lambda cfg, name: {"host": "local", "port": 8001, "working_dir": str(tmp_path)})
    monkeypatch.setattr(deploy_actions, "build_head_sha_command", lambda: ["echo", "deadbeef"])
    info = dr._uat_deploy_info("owner/repo")
    assert info["UAT_DEPLOYED_SHA"] == "deadbeef"
    assert info["UAT_BASE_URL"].startswith("http://localhost:")


def test_ac2_agent_browser_flag(monkeypatch):
    monkeypatch.setattr(dr, "_uat_deploy_info", lambda repo: {})
    monkeypatch.setattr(agent_browser_runner, "is_available", lambda: True)
    assert dr.reviewer_env("o/r")["AGENT_BROWSER"] == "1"
    monkeypatch.setattr(agent_browser_runner, "is_available", lambda: False)
    assert dr.reviewer_env("o/r")["AGENT_BROWSER"] == "0"


def test_ac2_env_reaches_subprocess_env():
    env = dr.build_agent_env("reviewer", 0, {"AGENT_BROWSER": "1", "UAT_BASE_URL": "u"})
    assert env["AGENT_BROWSER"] == "1" and env["UAT_BASE_URL"] == "u"


def test_ac3_parser_accepts_optional_suffix():
    base = "Reviewer complete: 1 blockers, 2 suggestions, 3 nits, 4 follow-up tickets opened"
    assert dr.parse_reviewer_line(base)["design_gaps"] == 0
    got = dr.parse_reviewer_line(base + ", 5 design gaps")
    assert got == {"blockers": 1, "suggestions": 2, "nits": 3, "follow_ups": 4, "design_gaps": 5}
    assert dr.parse_reviewer_line("nothing here") is None


def test_ac3_run_stores_design_gaps(tmp_path, monkeypatch):
    line = "Reviewer complete: 0 blockers, 1 suggestion, 2 nits, 1 follow-up ticket opened, 3 design gaps"
    run, _ = _exec(tmp_path, monkeypatch, reviewer_detail=line)
    assert run.reviewer_findings["design_gaps"] == 3
    assert run.to_dict()["reviewer_findings"]["design_gaps"] == 3


def test_ac3_summary_exposes_design_gaps():
    from routers.sprint_artifact_service import build_post_sprint
    state = {"reviewer_status": "done", "reviewer_findings": {"design_gaps": 2}}
    out = build_post_sprint(state)
    assert out["reviewer"]["design_gaps"] == 2


# AC4 (screenshots on chore/design-gap-<N> branch PR) is an agent-instruction
# change in reviewer.md only; no code path exists to exercise in-process.
