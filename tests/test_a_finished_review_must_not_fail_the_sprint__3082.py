"""Behavioral tests for issue #3082 — a finished review must not fail the sprint."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import services.sprint_manager.dispatch_runner as dr  # noqa: E402
from services.sprint_manager.dispatch_runner import DispatchRun, execute_run  # noqa: E402

FIX = Path(__file__).parent / "fixtures" / "reviewer_endings_3082"
RUN_IDS = ["c02a3ad95afe", "4a2f8f35d60e", "d17ce0dcf85f", "6689176e5d65", "5920364802bc"]


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("COMMANDER_REVIEW_SOFT_FAIL", raising=False)
    monkeypatch.setattr(dr, "_open_sprint_pr", lambda run, *, cwd: 42)


def _run():
    return DispatchRun(run_id="r3082", sprint_label="sprint-1066", tickets=[1],
                       repo="owner/repo", sprint_branch="sprint/sprint-1066",
                       summary_issue_number=99) if "summary_issue_number" in DispatchRun.__dataclass_fields__ \
        else DispatchRun(run_id="r3082", sprint_label="sprint-1066", tickets=[1],
                         repo="owner/repo", sprint_branch="sprint/sprint-1066")


def _go(tmp_path, reviewer_replies, comment=True, monkeypatch=None):
    """reviewer_replies: list of callables(extra_env)->(ok, text), one per reviewer spawn."""
    calls = []
    replies = list(reviewer_replies)

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None,
              extra_env=None, **kw):
        if step == "reviewer":
            calls.append(prompt)
            return replies.pop(0)(extra_env)
        return True, "ok"

    monkeypatch.setattr(dr, "review_comment_exists", lambda run: comment)
    run = execute_run(_run(), repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    return run, calls


def _text(s):
    return lambda env: (True, s)


GOOD = '```json\n{"complete": true, "blockers": 0, "suggestions": 2, "nits": 1, "follow_ups": 1, "design_gaps": 0}\n```'


def test_ac1_structured_json_block_is_read(tmp_path, monkeypatch):
    run, calls = _go(tmp_path, [_text("Done, all fine. " + GOOD)], monkeypatch=monkeypatch)
    assert run.status == "done"
    assert run.reviewer_findings["suggestions"] == 2
    assert run.reviewer_findings["design_gaps"] == 0
    assert run.reviewer_warning is None
    assert len(calls) == 1


def test_ac1_result_file_is_read_and_path_given_in_env(tmp_path, monkeypatch):
    def writes_file(env):
        p = Path(env["REVIEW_RESULT_FILE"])
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"complete": True, "blockers": 0, "suggestions": 3,
                                 "nits": 0, "follow_ups": [11, 12], "design_gaps": 1}))
        return True, "Reviewer complete: sprint is good."
    run, calls = _go(tmp_path, [writes_file], monkeypatch=monkeypatch)
    assert run.status == "done"
    assert run.reviewer_findings["suggestions"] == 3
    assert run.reviewer_findings["follow_ups"] == 2
    assert run.reviewer_follow_ups == [11, 12]
    assert len(calls) == 1


def test_ac2_missing_result_triggers_one_result_only_retry(tmp_path, monkeypatch):
    run, calls = _go(tmp_path, [_text("I reviewed it, no blockers."), _text(GOOD)],
                     monkeypatch=monkeypatch)
    assert len(calls) == 2
    assert "Do NOT review again" in calls[1]
    assert run.status == "done"
    assert run.reviewer_findings["suggestions"] == 2
    assert run.reviewer_warning is None


def test_ac2_invalid_result_triggers_retry(tmp_path, monkeypatch):
    bad = '```json\n{"complete": "yes", "blockers": "none"}\n```'
    run, calls = _go(tmp_path, [_text(bad), _text(GOOD)], monkeypatch=monkeypatch)
    assert len(calls) == 2
    assert run.status == "done"
    assert run.reviewer_findings["nits"] == 1


def test_ac2_retry_happens_only_once(tmp_path, monkeypatch):
    run, calls = _go(tmp_path, [_text("prose"), _text("more prose")], comment=False,
                     monkeypatch=monkeypatch)
    assert len(calls) == 2
    assert run.status == "failed"


def test_ac3_comment_exists_continues_with_warning(tmp_path, monkeypatch):
    run, calls = _go(tmp_path, [_text("Reviewer complete: sprint-191, no blockers."),
                                _text("still prose")], comment=True, monkeypatch=monkeypatch)
    assert run.status == "done"
    assert run.reviewer_warning == "review posted, counts unknown"
    assert run.sprint_pr_number == 42
    rev = [o for o in run.outcomes if o.step == "reviewer"][0]
    assert rev.ok and "review posted, counts unknown" in rev.detail


def test_ac3_no_comment_fails_step(tmp_path, monkeypatch):
    run, _ = _go(tmp_path, [_text("prose"), _text("prose")], comment=False,
                 monkeypatch=monkeypatch)
    assert run.status == "failed"
    assert run.failed_step == "reviewer"
    assert run.sprint_pr_number is None


def test_ac4_blockers_stop_merge(tmp_path, monkeypatch):
    j = '```json\n{"complete": true, "blockers": 2, "suggestions": 0, "nits": 0, "follow_ups": 0, "design_gaps": 0}\n```'
    run, _ = _go(tmp_path, [_text(j)], monkeypatch=monkeypatch)
    assert run.status == "failed" and run.failed_step == "reviewer"
    assert run.sprint_pr_number is None


def test_ac4_complete_false_stops_merge(tmp_path, monkeypatch):
    j = '```json\n{"complete": false, "blockers": 0, "suggestions": 0, "nits": 0, "follow_ups": 0, "design_gaps": 0}\n```'
    run, _ = _go(tmp_path, [_text(j)], monkeypatch=monkeypatch)
    assert run.status == "failed" and run.sprint_pr_number is None


def test_ac4_sprint_190_prose_not_complete_stops_merge_even_with_comment(tmp_path, monkeypatch):
    run, _ = _go(tmp_path, [_text("Reviewer complete: sprint-190 is not complete. Posted on #5."),
                            _text("sprint-190 is not complete")], comment=True,
                 monkeypatch=monkeypatch)
    assert run.status == "failed" and run.failed_step == "reviewer"
    assert run.sprint_pr_number is None


@pytest.mark.parametrize("rid", RUN_IDS)
def test_ac5_real_log_endings_do_not_fail_when_review_posted(rid, tmp_path, monkeypatch):
    text = (FIX / f"{rid}.txt").read_text()
    assert text.strip(), "fixture must be non-empty"
    run, _ = _go(tmp_path, [_text(text), _text(text)], comment=True, monkeypatch=monkeypatch)
    if rid == "4a2f8f35d60e":  # the sprint-190 "is not complete" review: must still stop
        assert run.status == "failed" and run.failed_step == "reviewer"
        assert run.sprint_pr_number is None
        return
    assert run.status == "done", [(o.step, o.ok, o.detail) for o in run.outcomes]
    assert run.sprint_pr_number == 42
