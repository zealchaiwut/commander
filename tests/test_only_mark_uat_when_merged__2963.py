"""Tests for #2963: UAT only when the merge is on the sprint branch. Mocked git/gh."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402
from services.sprint_manager import ticket_verify as tv  # noqa: E402


def fake_git(merges_log="", feature_refs="", ancestor_rc=1, fetch_rc=0, full_log=""):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        sub = cmd[1]
        out, rc = "", 0
        if sub == "fetch":
            rc = fetch_rc
        elif sub == "log" and "--merges" in cmd:
            out = merges_log
        elif sub == "log":
            out = full_log
        elif sub == "branch":
            out = feature_refs
        elif sub == "merge-base":
            rc = ancestor_rc
        return SimpleNamespace(returncode=rc, stdout=out, stderr="")

    run.calls = calls
    return run


# AC1 -----------------------------------------------------------------
def test_ac1_merge_commit_naming_issue_is_merged():
    r = fake_git(merges_log="Merge feature/2963-x into sprint (issue #2963)\n")
    assert tv.issue_merged_on_branch(2963, "sprint/sprint-1", ".", r) is True


def test_ac1_issue_number_prefix_does_not_match():
    r = fake_git(merges_log="Merge (issue #29630)\n")
    assert tv.issue_merged_on_branch(2963, "sprint/sprint-1", ".", r) is False


def test_ac1_ancestor_feature_head_counts_as_merged():
    r = fake_git(feature_refs="origin/feature/2963-x\n", ancestor_rc=0)
    assert tv.issue_merged_on_branch(2963, "sprint/sprint-1", ".", r) is True


def test_ac1_not_merged_returns_false_and_fetch_failure_unknown():
    assert tv.issue_merged_on_branch(7, "b", ".", fake_git()) is False
    assert tv.issue_merged_on_branch(7, "b", ".", fake_git(fetch_rc=1)) is None


# AC1 + AC5: refused merge -> failed step + SIT label + comment
def test_ac5_refused_merge_fails_step_and_moves_to_sit(monkeypatch):
    import github_client
    from services.sprint_manager import state_machine as sm

    transitions, comments = [], []
    monkeypatch.setattr(sm, "transition",
                        lambda n, st, **k: transitions.append((n, st)))
    monkeypatch.setattr(github_client, "add_comment",
                        lambda n, body, **k: comments.append((n, body)))
    run = SimpleNamespace(sprint_branch="sprint/sprint-9", repo="o/r")

    ok, why = dr._check_tester_merge(run, 55, ".", merge_check=lambda *a: False)

    assert ok is False
    assert why == "tester reported pass but merge not on sprint branch"
    assert transitions == [(55, sm.TicketState.SIT)]
    assert comments and "SIT" in comments[0][1]


def test_merged_ticket_passes_without_demotion(monkeypatch):
    from services.sprint_manager import state_machine as sm
    monkeypatch.setattr(sm, "transition",
                        lambda *a, **k: pytest.fail("must not demote"))
    run = SimpleNamespace(sprint_branch="sprint/sprint-9", repo="o/r")
    assert dr._check_tester_merge(run, 1, ".", merge_check=lambda *a: True) == (True, "")
    # unknown (git unavailable) fails open
    assert dr._check_tester_merge(run, 1, ".", merge_check=lambda *a: None) == (True, "")


# AC2: finish_feature/default verify never forces UAT for unmerged ticket
def test_ac2_default_verify_does_not_force_uat_when_unmerged(monkeypatch):
    from services.sprint_manager import state_machine as sm
    called = []
    monkeypatch.setattr(sm, "transition", lambda *a, **k: called.append(a))
    run = SimpleNamespace(sprint_branch="sprint/sprint-9", repo="o/r")
    monkeypatch.setattr(dr._CURRENT, "run", run, raising=False)
    monkeypatch.setattr(dr, "_default_merge_check", lambda *a, **k: False)
    try:
        dr._default_verify(step="tester", issue=5, repo="o/r", report="done")
    except Exception:
        pass
    assert called == []


# AC3 / AC5: failed ticket commits on the sprint branch block the PR
def test_ac3_failed_ticket_commits_detected():
    r = fake_git(full_log="docs: wrap-up for #2916\x00feat: other (#10)\x00")
    assert tv.failed_ticket_commits("sprint/s", "2026-01-01", [2916, 11], ".", r) == [2916]
    assert tv.failed_ticket_commits("sprint/s", "", [], ".", r) == []


def test_ac3_unmerged_commits_use_failed_tickets_only(monkeypatch):
    seen = {}

    def fake(branch, since, failed, cwd, run=None):
        seen["failed"] = failed
        return [2916]

    monkeypatch.setattr(tv, "failed_ticket_commits", fake)
    run = SimpleNamespace(
        sprint_branch="sprint/s", started_at="t", tickets=[1, 2916],
        outcomes=[SimpleNamespace(issue=1, step="tester", ok=True)])
    assert dr._unmerged_ticket_commits(run, ".") == [2916]
    assert seen["failed"] == [2916]


# AC4: sign-off excludes unmerged UAT tickets
def test_ac4_signoff_splits_unmerged(monkeypatch, tmp_path):
    from routers import signoff_service as ss
    monkeypatch.setattr(tv, "issue_merged_on_any",
                        lambda n, b, c, run=None: {1: True, 2: False, 3: None}[n])
    issues = [{"number": n, "title": f"t{n}"} for n in (1, 2, 3)]
    ok, bad = ss._split_unmerged(tmp_path, "o/r", "sprint-9", issues)
    assert [i["number"] for i in ok] == [1, 3]
    assert [i["number"] for i in bad] == [2]


def test_ac4_signoff_apply_skips_unmerged(monkeypatch, tmp_path):
    import server
    import github_client
    from routers import signoff_service as ss
    monkeypatch.setattr(server, "_project_root_path", lambda p: tmp_path)
    monkeypatch.setattr(ss, "_server", lambda: server)
    monkeypatch.setattr(github_client, "list_open_uat_issues_by_sprint_label",
                        lambda label, repo_name=None: [
                            {"number": 1, "title": "a", "url": "u"},
                            {"number": 2, "title": "b", "url": "u"}])
    monkeypatch.setattr(tv, "issue_merged_on_any",
                        lambda n, b, c, run=None: n == 1)
    approved = []
    monkeypatch.setattr(github_client, "approve_issue",
                        lambda n, repo_name=None: approved.append(n))
    prev = ss.uat_signoff_preview("o/r", "sprint-9")
    assert [i["number"] for i in prev["issues"]] == [1]
    assert [i["number"] for i in prev["skipped_unmerged"]] == [2]
    ss.uat_signoff_apply("o/r", "sprint-9")
    assert approved == [1]
