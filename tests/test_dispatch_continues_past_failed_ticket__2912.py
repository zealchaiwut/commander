"""#2912 — dispatch continues past a failed ticket (fake spawn steps, no live HTTP)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import services.sprint_manager.dispatch_runner as dr  # noqa: E402
from services.sprint_manager.dispatch_runner import DispatchRun, WRAPUP_STEPS, execute_run  # noqa: E402

DEPS = {4: [2]}


def _go(tmp_path, monkeypatch, **run_kw):
    seen = []

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        seen.append((step, issue))
        if issue == 2 and step == "coder":
            return False, "boom"
        if step == "reviewer":  # #2959: a missing findings line now fails the step
            return True, "Reviewer complete: 0 blockers, 0 suggestions, 0 nits, 0 follow-up tickets opened, 0 design gaps"
        return True, "ok"

    monkeypatch.setattr(dr, "_open_sprint_pr", lambda run, *, cwd, **k: 99)
    run = DispatchRun(run_id="r2912", sprint_label="sprint-1041", tickets=[1, 2, 3, 4],
                      repo="owner/repo", sprint_branch="sprint/sprint-1041", **run_kw)
    run = execute_run(run, repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None,
                      deps_fn=lambda i: DEPS.get(i, []))
    return run, seen


def test_failure_continues_independent_skips_dependent_and_wraps_up(tmp_path, monkeypatch):
    run, seen = _go(tmp_path, monkeypatch)
    assert ("coder", 3) in seen and ("tester", 3) in seen
    assert not any(i == 4 for _, i in seen)
    assert run.failed_tickets == [2]
    assert run.dependency_skipped == [4]
    assert run.stop_reason == "completed_with_failures"
    assert [s for s, i in seen if i == 0] == list(WRAPUP_STEPS)
    assert run.sprint_pr_number == 99
    d = run.to_dict()
    assert d["failed_tickets"] == [2] and d["dependency_skipped"] == [4]


def test_stop_on_failure_true_stops_at_failed_ticket(tmp_path, monkeypatch):
    run, seen = _go(tmp_path, monkeypatch, stop_on_failure=True)
    assert run.status == "failed"
    assert run.failed_issue == 2
    assert not any(i in (3, 4) for _, i in seen)
    assert not any(i == 0 for _, i in seen)


def test_default_is_keep_going_and_request_body_default():
    assert DispatchRun(run_id="x", sprint_label="s", tickets=[]).stop_on_failure is False
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))
    from routers.sprints import SprintDispatchBody
    assert SprintDispatchBody().stop_on_failure is False
    assert SprintDispatchBody(stop_on_failure=True).stop_on_failure is True


def test_all_tickets_fail_no_wrapup(tmp_path, monkeypatch):
    seen = []

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **kw):
        seen.append((step, issue))
        return False, "x"

    run = DispatchRun(run_id="r2912b", sprint_label="sprint-1041", tickets=[1, 2],
                      repo="owner/repo", sprint_branch="sprint/sprint-1041")
    run = execute_run(run, repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None,
                      deps_fn=lambda i: [])
    assert run.status == "failed"
    assert not any(i == 0 for _, i in seen)
