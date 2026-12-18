"""Behavioral tests for issue #2343, reviewer-only since #2960.

After the last ticket's tester step succeeds, execute_run invokes the reviewer
wrap-up once (sprint-level) before opening the sprint→develop PR. A reviewer
failure halts the run with failed_step set and never opens the PR.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = REPO_ROOT / "apps" / "dashboard"
for _p in (str(REPO_ROOT), str(DASHBOARD_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from services.sprint_manager.dispatch_runner import (  # noqa: E402
    DispatchRun,
    WRAPUP_STEPS,
    execute_run,
)

REVIEWER_LINE = "Reviewer complete: 0 blockers, 0 suggestions, 0 nits, 0 follow-up tickets opened"


def _run(tickets=(1,), sprint_branch="sprint/sprint-1029"):
    return DispatchRun(
        run_id="r2343",
        sprint_label="sprint-1029",
        tickets=list(tickets),
        repo="owner/repo",
        sprint_branch=sprint_branch,
    )


def _ok(step):
    return REVIEWER_LINE if step == "reviewer" else "ok"


def test_wrapup_is_reviewer_only():
    assert tuple(WRAPUP_STEPS) == ("reviewer",)


def test_reviewer_runs_once_before_pr(tmp_path, monkeypatch):
    import services.sprint_manager.dispatch_runner as dr

    seen_steps: list[tuple[str, int]] = []
    pr_calls: list[str] = []

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        seen_steps.append((step, issue))
        return True, _ok(step)

    def fake_open(run, *, cwd, **kw):
        wrap = [o.step for o in run.outcomes if o.step in WRAPUP_STEPS]
        assert wrap == ["reviewer"], f"PR opened before the review finished: {wrap}"
        pr_calls.append("opened")
        return 42

    monkeypatch.setattr(dr, "_open_sprint_pr", fake_open)

    run = execute_run(_run(), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)

    assert run.status == "done"
    assert run.sprint_pr_number == 42
    assert pr_calls == ["opened"]
    assert seen_steps == [("coder", 1), ("tester", 1), ("reviewer", 0)]


def test_reviewer_failure_halts_before_pr(tmp_path, monkeypatch):
    import services.sprint_manager.dispatch_runner as dr

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        if step == "reviewer":
            return False, "reviewer blew up"
        return True, "ok"

    def boom_pr(*a, **k):
        raise AssertionError("sprint PR must not open after a review failure")

    monkeypatch.setattr(dr, "_open_sprint_pr", boom_pr)

    run = execute_run(_run(), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)

    assert run.status == "failed"
    assert run.failed_step == "reviewer"
    assert run.sprint_pr_number is None


def test_skip_review_bypasses_wrapup_but_still_opens_pr(tmp_path, monkeypatch):
    import services.sprint_manager.dispatch_runner as dr

    monkeypatch.setenv("COMMANDER_SKIP_REVIEW", "1")
    seen = []

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        seen.append(step)
        return True, "ok"

    monkeypatch.setattr(dr, "_open_sprint_pr", lambda run, *, cwd, **kw: 7)

    run = execute_run(_run(), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)

    assert run.status == "done"
    assert run.sprint_pr_number == 7
    assert "reviewer" not in seen
    skipped = [o for o in run.outcomes if o.step in WRAPUP_STEPS]
    assert [o.step for o in skipped] == ["reviewer"]
    assert "skipped" in skipped[0].detail


def test_reviewer_uses_configured_model(tmp_path, monkeypatch):
    import services.sprint_manager.dispatch_runner as dr
    from services.sprint_manager.dispatch_runner import ProjectDispatchConfig

    models_seen = {}

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        models_seen[step] = model
        return True, _ok(step)

    monkeypatch.setattr(dr, "_open_sprint_pr", lambda run, *, cwd, **kw: 1)

    cfg = ProjectDispatchConfig(
        repo_name="owner/repo",
        coder_prompt="coder {issue_url}",
        tester_prompt="tester {issue_url}",
        coder_worktree=tmp_path,
        tester_worktree=tmp_path,
        coder_model="coder-model",
        reviewer_model="reviewer-model-x",
    )

    execute_run(_run(), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None, config=cfg)

    assert models_seen["reviewer"] == "reviewer-model-x"


def test_no_sprint_branch_skips_wrapup_and_pr(tmp_path, monkeypatch):
    import services.sprint_manager.dispatch_runner as dr

    seen = []

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        seen.append(step)
        return True, "ok"

    def boom_pr(*a, **k):
        raise AssertionError("no sprint branch means no PR")

    monkeypatch.setattr(dr, "_open_sprint_pr", boom_pr)

    run = execute_run(
        _run(sprint_branch=None), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None,
    )

    assert run.status == "done"
    assert seen == ["coder", "tester"]
    assert not any(o.step in WRAPUP_STEPS for o in run.outcomes)
