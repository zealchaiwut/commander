"""Issue #2958 — Sprint Executive Summary issue on every dispatch. Mocked GitHub only."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
for p in (str(REPO_ROOT), str(REPO_ROOT / "apps" / "dashboard")):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")
os.environ.setdefault("COMMANDER_DISABLE_NEON", "1")

import github_client  # noqa: E402
from services.sprint_manager import dispatch_runner as dr  # noqa: E402
from services.sprint_manager import dispatch_summary as ds  # noqa: E402
from services.sprint_manager import summary as summary_mod  # noqa: E402
from services.sprint_manager import summary_compat  # noqa: E402


class FakeGH:
    """In-memory GitHub: issues keyed by number."""
    def __init__(self, fail_create=False):
        self.issues = {}
        self.created = []
        self.updated = []
        self.fail_create = fail_create

    def search(self, title, repo_name=None):
        return [{"number": n, "url": f"https://x/{n}", "state": "open", "title": i["title"]}
                for n, i in self.issues.items() if i["title"] == title]

    def create(self, title, body, labels, repo_name=None, milestone=None):
        if self.fail_create:
            raise RuntimeError("gh boom")
        n = 100 + len(self.issues)
        self.issues[n] = {"title": title, "body": body, "labels": labels}
        self.created.append((title, labels))
        return n, f"https://x/{n}"

    def get(self, n, repo_name=None):
        return {"number": n, "body": self.issues[n]["body"], "stateReason": None,
                "createdAt": "2999-01-01T00:00:00Z"}

    def update(self, n, body, repo_name=None):
        self.issues[n]["body"] = body
        self.updated.append(n)


@pytest.fixture
def gh(monkeypatch):
    fake = FakeGH()
    monkeypatch.setattr(github_client, "search_issues_by_title", fake.search)
    monkeypatch.setattr(github_client, "create_issue", fake.create)
    monkeypatch.setattr(github_client, "get_issue", fake.get)
    monkeypatch.setattr(github_client, "update_issue_body", fake.update)
    monkeypatch.setattr(github_client, "add_comment", lambda *a, **k: None)
    monkeypatch.setattr(github_client, "reopen_issue", lambda *a, **k: None)
    monkeypatch.setattr(summary_mod.subprocess, "run", MagicMock())
    monkeypatch.setattr(summary_compat.subprocess, "run", MagicMock())
    monkeypatch.setattr(summary_mod.time, "sleep", lambda *_: None)
    monkeypatch.setattr(dr, "_ticket_titles", lambda repo, tickets: {str(t): f"T{t}" for t in tickets})
    return fake


def _run(tmp_path, rid="r1", label="sprint-77"):
    return dr.DispatchRun(run_id=rid, sprint_label=label, tickets=[1, 2], repo="o/r")


def _spawn_ok(role, issue, *a, **k):
    return True, "ok"


def test_ac1_creates_on_first_dispatch_with_labels_and_stores_on_run(gh, tmp_path):
    run = _run(tmp_path)
    ds.ensure_summary_issue(run, tmp_path)
    assert gh.created == [("Sprint 77 Executive Summary", ["docs", "sprint-77", "sprint-summary"])]
    assert run.summary_issue_number and run.summary_issue_url
    saved = dr.load_run("r1", tmp_path)
    assert saved["summary_issue_number"] == run.summary_issue_number
    assert saved["summary_issue_url"] == run.summary_issue_url
    assert dr.run_state("r1", tmp_path)["summary_issue_number"] == run.summary_issue_number


def test_ac1_redispatch_reuses_issue_no_duplicate(gh, tmp_path):
    r1, r2 = _run(tmp_path, "r1"), _run(tmp_path, "r2")
    ds.ensure_summary_issue(r1, tmp_path)
    ds.ensure_summary_issue(r2, tmp_path)
    assert len(gh.created) == 1
    assert r1.summary_issue_number == r2.summary_issue_number


def test_ac1_get_dispatch_endpoint_returns_summary_fields(gh, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import server
    from routers import sprints
    run = _run(tmp_path)
    ds.ensure_summary_issue(run, tmp_path)
    monkeypatch.setattr(sprints, "_commander_repo_root", lambda: tmp_path)
    import snapshot_cache
    monkeypatch.setattr(snapshot_cache, "serve", lambda key, load: load())
    r = TestClient(server.app).get("/api/sprints/dispatch/r1")
    assert r.status_code == 200
    assert r.json()["summary_issue_number"] == run.summary_issue_number
    assert r.json()["summary_issue_url"] == run.summary_issue_url


def test_ac1_execute_run_creates_and_ac2_updates_at_end(gh, tmp_path):
    run = _run(tmp_path)
    out = dr.execute_run(run, repo_root=tmp_path, cwd=tmp_path, spawn=_spawn_ok,
                         verify=None, summary_issues=True)
    assert out.status == "done"
    assert len(gh.created) == 1
    n = out.summary_issue_number
    assert n in gh.updated
    body = gh.issues[n]["body"]
    assert "#1" in body and "#2" in body
    assert "ok" in body


def test_ac2_failed_run_body_has_reason_branch_pr_error_and_reviewer(gh, tmp_path):
    run = _run(tmp_path)
    ds.ensure_summary_issue(run, tmp_path)
    run.status = "failed"
    run.outcomes = [dr.StepOutcome(issue=1, step="coder", ok=False, detail="tests exploded")]
    run.sprint_branch = "sprint/sprint-77"
    run.sprint_pr_error = "no commits ahead"
    run.reviewer_findings = {"blockers": 2}
    ds.update_summary_issue(run, tmp_path)
    body = gh.issues[run.summary_issue_number]["body"]
    assert "tests exploded" in body
    assert "failed" in body
    assert "sprint/sprint-77" in body
    assert "sprint_pr_error: no commits ahead" in body
    assert "2 blockers" in body  # #2959 findings format


def test_ac2_pr_number_shown(gh, tmp_path):
    run = _run(tmp_path)
    ds.ensure_summary_issue(run, tmp_path)
    run.status = "done"
    run.sprint_pr_number = 555
    ds.update_summary_issue(run, tmp_path)
    assert "#555" in gh.issues[run.summary_issue_number]["body"]


def test_ac3_finish_updates_same_issue_never_creates(gh, tmp_path):
    run = _run(tmp_path)
    ds.ensure_summary_issue(run, tmp_path)
    before = len(gh.created)
    res = ds.update_summary_for_finish("o/r", "sprint-77", "merged ok")
    assert res["summary_issue_number"] == run.summary_issue_number
    assert len(gh.created) == before
    assert "merged ok" in gh.issues[run.summary_issue_number]["body"]
    ds.update_summary_for_finish("o/r", "sprint-77", "merged again")
    body = gh.issues[run.summary_issue_number]["body"]
    assert body.count("## Final state") == 1


def test_ac3_finish_without_issue_surfaces_error_not_create(gh):
    res = ds.update_summary_for_finish("o/r", "sprint-77", "x")
    assert "summary_error" in res
    assert gh.created == []


def test_ac3_finish_gh_failure_surfaced(gh, monkeypatch):
    monkeypatch.setattr(github_client, "search_issues_by_title",
                        MagicMock(side_effect=RuntimeError("gh down")))
    res = ds.update_summary_for_finish("o/r", "sprint-77", "x")
    assert "gh down" in res["summary_error"]


def test_ac3_complete_after_dispatch_helper_reports_error(gh):
    from routers import sprints
    assert sprints._update_summary_after_merge("o/r", "sprint-77", "https://pr") is not None
    gh.issues[100] = {"title": "Sprint 77 Executive Summary", "body": "b", "labels": []}
    assert sprints._update_summary_after_merge("o/r", "sprint-77", "https://pr") is None
    assert "https://pr" in gh.issues[100]["body"]


def test_ac4_create_failure_records_error_and_run_continues(tmp_path, monkeypatch):
    fake = FakeGH(fail_create=True)
    monkeypatch.setattr(github_client, "search_issues_by_title", fake.search)
    monkeypatch.setattr(github_client, "create_issue", fake.create)
    monkeypatch.setattr(summary_mod.subprocess, "run", MagicMock())
    monkeypatch.setattr(summary_compat.subprocess, "run", MagicMock())
    monkeypatch.setattr(summary_mod.time, "sleep", lambda *_: None)
    monkeypatch.setattr(dr, "_ticket_titles", lambda repo, tickets: {})
    run = _run(tmp_path)
    out = dr.execute_run(run, repo_root=tmp_path, cwd=tmp_path, spawn=_spawn_ok,
                         verify=None, summary_issues=True)
    assert out.status == "done"
    assert out.summary_issue_number is None
    assert out.summary_issue_error
    st = dr.run_state("r1", tmp_path)
    assert st["summary_issue_error"] == out.summary_issue_error
    assert dr.dispatch_live_fields(st)["summary_issue_error"] == out.summary_issue_error


def test_ac5_summary_issue_excluded_from_dispatch_resolution():
    from services.sprint_manager import ticket_retry
    issues = [
        {"number": 1, "state": "open", "labels": [{"name": "sprint-77"}, {"name": "backlog"}]},
        {"number": 9, "state": "open", "labels": [{"name": "sprint-77"}, {"name": "sprint-summary"},
                                                    {"name": "backlog"}]},
    ]
    gc = MagicMock()
    gc.list_issues.return_value = issues
    assert ticket_retry.open_issue_numbers_for_label(gc, "sprint-77", "o/r") == [1]
