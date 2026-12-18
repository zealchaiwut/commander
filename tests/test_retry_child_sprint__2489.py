"""AC tests for retry-child API (issue #2489). In-process, no live HTTP."""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

from routers import sprints_service  # noqa: E402
import db as _db  # noqa: E402
import project_resolver  # noqa: E402
from services.sprint_manager import ticket_retry  # noqa: E402
from services.sprint_manager import dispatch_runner  # noqa: E402

REPO = "owner/repo"


class FakeGH:
    def __init__(self, issues):
        self.issues = {n: list(l) for n, l in issues.items()}
        self.comments = []
        self.assigned = []
        self.label_edits = []
        self.created = []

    def _iss(self, n):
        return {"number": n, "state": "open", "labels": [{"name": x} for x in self.issues[n]]}

    def get_issue_live(self, n, repo_name=None):
        return self._iss(n)

    def list_issues(self, sprint, repo_name=None):
        return [self._iss(n) for n in self.issues]

    def list_all_open_issues(self, repo_name=None, limit=200):
        return [self._iss(n) for n in self.issues]

    def list_sprint_labels(self, repo_name=None):
        return list(self.created)

    def create_label(self, name, color, desc, repo_name=None):
        if name not in self.created:
            self.created.append(name)

    def assign_sprint_by_label(self, n, label, repo_name=None):
        self.assigned.append((n, label))
        self.issues[n] = [x for x in self.issues[n] if not x.startswith("sprint-")] + [label]

    def update_labels(self, n, add=None, remove=None, repo_name=None):
        self.label_edits.append((n, list(add or []), list(remove or [])))
        cur = [x for x in self.issues[n] if x not in (remove or [])]
        self.issues[n] = cur + [a for a in (add or []) if a not in cur]

    def add_comment(self, n, body, repo_name=None):
        self.comments.append((n, body))

    def invalidate(self, *a, **k):
        pass


@pytest.fixture
def env(tmp_path, monkeypatch):
    gh = FakeGH({
        10: ["sprint-7", "needs-rework"],
        11: ["sprint-7", "needs-rework"],
        12: ["sprint-7", "needs-rework"],
        13: ["sprint-7", "UAT"],
    })
    cdir = tmp_path / ".commander"
    (cdir / "sprints").mkdir(parents=True)

    def _read(root, label):
        p = cdir / "sprints" / f"{label}-plan.json"
        return json.loads(p.read_text()) if p.exists() else None

    def _write(root, label, plan):
        (cdir / "sprints" / f"{label}-plan.json").write_text(json.dumps(plan))

    srv = types.SimpleNamespace(
        github_client=gh, _commander_dir=lambda root: cdir,
        _read_plan_json=_read, _write_plan_json=_write,
    )
    monkeypatch.setattr(sprints_service, "_server", lambda: srv)

    def _repo(p):
        if p != REPO:
            raise HTTPException(404, "unknown project")
        return REPO
    monkeypatch.setattr(project_resolver, "resolve_project_repo", _repo)
    monkeypatch.setattr(project_resolver, "resolve_project_path", lambda p: tmp_path)

    rows = {}
    monkeypatch.setattr(_db, "get_sprint_children",
                        lambda parent, project=None: [r for r in rows.values()
                                                      if r.get("parent_label") == parent])
    monkeypatch.setattr(_db, "get_sprint", lambda label, project=None: rows.get(label))

    def _setp(label, project, parent):
        rows[label] = {"label": label, "project": project, "state": "draft", "parent_label": parent}
    monkeypatch.setattr(_db, "set_sprint_parent_label", _setp)
    return types.SimpleNamespace(gh=gh, rows=rows, cdir=cdir, root=tmp_path)


def test_creates_child_with_plan_parent_and_db(env):
    r = sprints_service.retry_child("sprint-7", REPO, [10, 11], "ticket", None)
    assert r == {"child_label": "sprint-7.1", "tickets": [10, 11], "mode": "ticket"}
    assert {(n, l) for n, l in env.gh.assigned} == {(10, "sprint-7.1"), (11, "sprint-7.1")}
    plan = json.loads((env.cdir / "sprints" / "sprint-7.1-plan.json").read_text())
    assert plan["parent"] == "sprint-7" and plan["tickets"] == [10, 11]
    assert env.rows["sprint-7.1"]["parent_label"] == "sprint-7"


def test_default_tickets_is_all_failed(env):
    r = sprints_service.retry_child("sprint-7", REPO, [], "ticket", None)
    assert r["tickets"] == [10, 11, 12]


def test_appends_to_undispatched_child(env):
    sprints_service.retry_child("sprint-7", REPO, [10, 11], "ticket", None)
    r = sprints_service.retry_child("sprint-7", REPO, [12], "ticket", None)
    assert r["child_label"] == "sprint-7.1"
    assert "sprint-7.2" not in env.gh.created
    plan = json.loads((env.cdir / "sprints" / "sprint-7.1-plan.json").read_text())
    assert plan["tickets"] == [10, 11, 12]


def test_ticket_mode_resets_to_backlog(env):
    sprints_service.retry_child("sprint-7", REPO, [10], "ticket", None)
    assert "backlog" in env.gh.issues[10] and "needs-rework" not in env.gh.issues[10]


def test_step_mode_keeps_coder_work_at_sit(env):
    sprints_service.retry_child("sprint-7", REPO, [10], "step", None)
    assert "SIT" in env.gh.issues[10]
    assert "backlog" not in env.gh.issues[10] and "needs-rework" not in env.gh.issues[10]


def test_step_mode_skips_coder_in_dispatch(monkeypatch):
    import github_client
    monkeypatch.setattr(github_client, "get_issue_live",
                        lambda n, repo_name=None: {"labels": [{"name": "SIT"}]})
    run = types.SimpleNamespace(sprint_label="sprint-7.1", repo=REPO)
    assert dispatch_runner._skip_coder_for_step_retry(run, 10, object()) is True
    run2 = types.SimpleNamespace(sprint_label="sprint-7", repo=REPO)
    assert dispatch_runner._skip_coder_for_step_retry(run2, 10, object()) is False


def test_note_posted_with_header(env):
    sprints_service.retry_child("sprint-7", REPO, [10], "ticket", "fix the flaky bit")
    assert len(env.gh.comments) == 1
    n, body = env.gh.comments[0]
    assert n == 10 and body.startswith("Retry note (sprint-7.1)") and "fix the flaky bit" in body


def test_child_label_resolves_for_dispatch_and_issue_lookup(env):
    from services.sprint_manager import sprint_branch
    assert sprint_branch.sprint_label_for_issue({"labels": [{"name": "sprint-7.1"}]}) == "sprint-7.1"
    sprints_service.retry_child("sprint-7", REPO, [10, 11], "step", None)
    nums = ticket_retry.open_issue_numbers_for_label(env.gh, "sprint-7.1", REPO)
    assert sorted(nums) == [10, 11]


def test_dispatch_resolves_tickets_for_child_label(env, monkeypatch):
    from routers import sprints
    import github_client
    monkeypatch.setattr(github_client, "list_all_open_issues", env.gh.list_all_open_issues)
    monkeypatch.setattr(github_client, "list_issues", env.gh.list_issues)
    sprints_service.retry_child("sprint-7", REPO, [10, 11], "ticket", None)
    body = types.SimpleNamespace(all=True, tickets=[], order=None)
    got = sprints._resolve_dispatch_tickets("sprint-7.1", body, repo=REPO)
    assert sorted(got) == [10, 11]


def test_non_failed_tickets_409(env):
    with pytest.raises(HTTPException) as e:
        sprints_service.retry_child("sprint-7", REPO, [10, 13], "ticket", None)
    assert e.value.status_code == 409
    assert e.value.detail["tickets"] == [13]
    assert env.gh.assigned == []


def test_unknown_project_404_via_http(env, monkeypatch):
    from routers import sprints
    monkeypatch.setattr(sprints, "invalidate_board", lambda p: None)
    app = FastAPI()
    app.include_router(sprints.router)
    c = TestClient(app)
    r = c.post("/api/sprints/sprint-7/retry-child", json={"project": "nope/none"})
    assert r.status_code == 404
    r = c.post("/api/sprints/sprint-7/retry-child", json={"project": REPO, "tickets": [13]})
    assert r.status_code == 409
    r = c.post("/api/sprints/sprint-7/retry-child", json={"project": REPO, "tickets": [10], "mode": "step"})
    assert r.status_code == 200 and r.json()["child_label"] == "sprint-7.1"
