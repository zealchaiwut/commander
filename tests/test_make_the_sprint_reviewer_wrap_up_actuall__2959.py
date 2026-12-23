"""Behavioral tests for issue #2959 — reviewer wrap-up inputs and findings handling."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import services.sprint_manager.dispatch_runner as dr  # noqa: E402
from services.sprint_manager.dispatch_runner import DispatchRun, execute_run  # noqa: E402
from services.sprint_manager.dispatch_summary import build_dispatch_section  # noqa: E402

LINE = "Reviewer complete: 1 blockers, 2 suggestions, 3 nits, 2 follow-up tickets opened, 0 design gaps"


def _run():
    r = DispatchRun(run_id="r2959", sprint_label="sprint-1049", tickets=[1],
                    repo="owner/repo", sprint_branch="sprint/sprint-1049")
    r.summary_issue_number = 77
    return r


def _fake_git(args, **kw):
    if args[:2] == ["git", "merge-base"]:
        assert args[2:] == ["origin/develop", "origin/sprint/sprint-1049"]
        return subprocess.CompletedProcess(args, 0, stdout="abc123\n", stderr="")
    return subprocess.CompletedProcess(args, 0, stdout="", stderr="")


def _exec(tmp_path, monkeypatch, detail):
    monkeypatch.setattr(dr, "_open_sprint_pr", lambda run, *, cwd: 1)
    monkeypatch.setattr(dr, "reviewer_env", lambda repo: {"AGENT_BROWSER": "1"})
    monkeypatch.setattr(dr.subprocess, "run", lambda a, **k: _fake_git(a, **k)
                        if a and a[0] == "git" else subprocess.CompletedProcess(a, 0, "", ""))
    calls = {}

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        calls[step] = {"prompt": prompt, **kw}
        return True, (detail if step == "reviewer" else "ok")

    run = execute_run(_run(), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    return run, calls


def test_ac1_prompt_and_env_include_inputs(tmp_path, monkeypatch):
    monkeypatch.delenv("COMMANDER_REVIEW_SOFT_FAIL", raising=False)
    _, calls = _exec(tmp_path, monkeypatch, LINE)
    env = calls["reviewer"]["extra_env"]
    expect = {"SPRINT_SUMMARY_ISSUE": "77", "BASE_REF": "abc123",
              "HEAD_REF": "origin/sprint/sprint-1049", "REPO": "owner/repo",
              "SPRINT_LABEL": "sprint-1049"}
    for k, v in expect.items():
        assert env[k] == v
        assert f"{k}={v}" in calls["reviewer"]["prompt"]
    assert env["AGENT_BROWSER"] == "1"  # existing env preserved


def test_ac4_missing_findings_line_fails_step(tmp_path, monkeypatch):
    monkeypatch.delenv("COMMANDER_REVIEW_SOFT_FAIL", raising=False)
    run, _ = _exec(tmp_path, monkeypatch, "please re-run /rev with the number")
    rev = [o for o in run.outcomes if o.step == "reviewer"][-1]
    assert rev.ok is False
    assert rev.detail == "reviewer produced no findings line"
    assert run.status == "failed"


def test_ac4_soft_fail_is_warning(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_REVIEW_SOFT_FAIL", "1")
    run, _ = _exec(tmp_path, monkeypatch, "nothing useful")
    rev = [o for o in run.outcomes if o.step == "reviewer"][-1]
    assert rev.ok is True
    assert run.reviewer_warning == "reviewer produced no findings line"
    assert run.status != "failed"


def test_ac3_ac5_findings_parsed_stored_and_shown(tmp_path, monkeypatch):
    monkeypatch.delenv("COMMANDER_REVIEW_SOFT_FAIL", raising=False)
    detail = "Follow-up tickets: #101, #102\n" + LINE
    run, _ = _exec(tmp_path, monkeypatch, detail)
    assert run.reviewer_findings == {"blockers": 1, "suggestions": 2, "nits": 3,
                                     "follow_ups": 2, "design_gaps": 0}
    assert run.reviewer_follow_ups == [101, 102]
    d = run.to_dict()
    assert d["reviewer_follow_ups"] == [101, 102]
    live = dr.dispatch_live_fields(d)
    assert live["reviewer_findings"]["blockers"] == 1
    assert live["reviewer_follow_ups"] == [101, 102]
    body = build_dispatch_section(run, final=True)
    assert "1 blockers, 2 suggestions, 3 nits, 2 follow-ups" in body
    assert "#101, #102" in body


def test_ac2_reviewer_doc_not_asserted_by_source():
    # AC2/AC3 label+instruction content is agent-prompt text with no code path;
    # parser behavior for the follow-up line is covered above.
    assert dr.parse_follow_up_tickets("no such line") == []
