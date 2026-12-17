"""#2955 — DAG order honours ``Depends on:``; dependents of failed/unknown deps skipped.

Behavioural tests: preview-dag via TestClient, runner via fake spawn. No live HTTP.
"""
from __future__ import annotations

import sys
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "apps" / "dashboard"),
           str(REPO_ROOT / "services" / "sprint_manager")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import services.sprint_manager.dispatch_runner as dr  # noqa: E402
from services.sprint_manager.dispatch_runner import DispatchRun, execute_run  # noqa: E402


def _issue(n, body="no deps"):
    return {"number": n, "title": f"T{n}", "state": "open", "body": body,
            "url": f"https://github.com/test/repo/issues/{n}",
            "labels": [{"name": "sprint-10"}]}


@contextmanager
def _client(tmp_path, issues, live=None):
    sys.modules.pop("server", None)
    import server as srv
    from fastapi.testclient import TestClient
    live_mock = live or (lambda n, repo_name=None: (_ for _ in ()).throw(AssertionError("GitHub fetched")))
    with (
        patch.object(srv.github_client, "cached_open_issues_with_body", return_value=issues),
        patch.object(srv.github_client, "get_issue_live", side_effect=live_mock),
        patch("server._project_root_path", side_effect=lambda r: tmp_path / r.split("/")[-1]),
    ):
        yield TestClient(srv.app)


def _flat(levels):
    return [t for lvl in levels for t in lvl]


# AC1 + test 1
def test_preview_dag_uses_depends_on_from_mirror_body(tmp_path):
    # #1 depends on #3, which sorts after it ascending:
    issues = [_issue(1, "Depends on: #3"), _issue(2), _issue(3)]
    with _client(tmp_path, issues) as c:
        r = c.get("/api/sprints/sprint-10/preview-dag?project=test/repo")
    assert r.status_code == 200, r.text
    levels = r.json()["levels"]
    assert _flat(levels).index("#3") < _flat(levels).index("#1")
    assert len(levels) >= 2


def test_preview_dag_three_tickets_order_1_2_3(tmp_path):
    # #3 depends on #2, #2 depends on #1 -> strict chain 1,2,3
    issues = [_issue(3, "Depends on: #2"), _issue(2, "Depends on: #1"), _issue(1)]
    with _client(tmp_path, issues) as c:
        r = c.get("/api/sprints/sprint-10/preview-dag?project=test/repo")
    assert _flat(r.json()["levels"]) == ["#1", "#2", "#3"]


def test_preview_dag_ignores_dependency_outside_sprint(tmp_path):
    issues = [_issue(1, "Depends on: #999"), _issue(2)]
    with _client(tmp_path, issues) as c:
        r = c.get("/api/sprints/sprint-10/preview-dag?project=test/repo")
    assert r.status_code == 200
    assert sorted(_flat(r.json()["levels"])) == ["#1", "#2"]
    assert r.json()["cycles"] == []


def test_preview_dag_falls_back_to_github_when_body_absent(tmp_path):
    issues = [_issue(1), _issue(2), _issue(3)]
    issues[0]["body"] = None
    fetched = []

    def live(n, repo_name=None):
        fetched.append(n)
        return {"body": "Depends on: #3"}

    with _client(tmp_path, issues, live=live) as c:
        r = c.get("/api/sprints/sprint-10/preview-dag?project=test/repo")
    assert fetched == [1]
    fl = _flat(r.json()["levels"])
    assert fl.index("#3") < fl.index("#1")


# --- runner -----------------------------------------------------------------

def _run(tmp_path, monkeypatch, tickets, deps_fn, fail=(), **kw):
    seen = []

    def spawn(step, issue, repo, *, cwd, baseline_note, prompt=None, model=None, **k):
        seen.append((step, issue))
        if issue in fail and step == "coder":
            return False, "boom"
        return True, "ok"

    monkeypatch.setattr(dr, "_open_sprint_pr", lambda run, *, cwd, **k: 99)
    run = DispatchRun(run_id="r2955", sprint_label="sprint-1048", tickets=list(tickets),
                      repo="owner/repo", sprint_branch="sprint/sprint-1048", **kw)
    run = execute_run(run, repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None,
                      deps_fn=deps_fn)
    return run, seen


def _coder_order(seen):
    return [i for s, i in seen if s == "coder" and i != 0]


# AC2
def test_explicit_list_violating_depends_on_is_reordered(tmp_path, monkeypatch):
    deps = {1: [3]}
    run, seen = _run(tmp_path, monkeypatch, [1, 2, 3], lambda i: deps.get(i, []))
    order = _coder_order(seen)
    assert order.index(3) < order.index(1)
    assert run.tickets.index(3) < run.tickets.index(1)


# AC3
def test_pipelined_run_never_starts_ticket_before_later_listed_dependency(tmp_path, monkeypatch):
    deps = {1: [3]}
    run, seen = _run(tmp_path, monkeypatch, [1, 2, 3], lambda i: deps.get(i, []), pipeline=True)
    order = _coder_order(seen)
    assert order.index(3) < order.index(1)


# AC4 + test 2
def test_failed_dependency_skips_dependent_independent_still_runs(tmp_path, monkeypatch):
    deps = {3: [2]}
    run, seen = _run(tmp_path, monkeypatch, [1, 2, 3, 4], lambda i: deps.get(i, []), fail={2})
    assert run.failed_tickets == [2]
    assert run.dependency_skipped == [3]
    assert not any(i == 3 for _, i in seen)
    assert ("coder", 4) in seen and ("tester", 4) in seen


def test_skip_reason_is_dependency_failed_and_ticket_not_labelled(tmp_path, monkeypatch):
    events = []
    monkeypatch.setattr(dr, "_emit", lambda run, name, **kw: events.append((name, kw)))
    deps = {3: [2]}
    _run(tmp_path, monkeypatch, [2, 3], lambda i: deps.get(i, []), fail={2})
    assert ("ticket_skipped", {"ticket": 3, "reason": "dependency_failed"}) in events


def test_transitive_dependent_of_skipped_is_skipped(tmp_path, monkeypatch):
    deps = {3: [2], 4: [3]}
    run, seen = _run(tmp_path, monkeypatch, [2, 3, 4], lambda i: deps.get(i, []), fail={2})
    assert run.dependency_skipped == [3, 4]
    assert not any(i in (3, 4) for _, i in seen)


# test 3
def test_dependency_fetch_error_skips_with_dependency_unknown(tmp_path, monkeypatch):
    events = []
    monkeypatch.setattr(dr, "_emit", lambda run, name, **kw: events.append((name, kw)))

    def deps_fn(i):
        if i == 3:
            raise RuntimeError("gh down")
        return []

    run, seen = _run(tmp_path, monkeypatch, [1, 3, 4], deps_fn)
    assert not any(i == 3 for _, i in seen)
    assert ("ticket_skipped", {"ticket": 3, "reason": "dependency_unknown"}) in events
    assert ("coder", 1) in seen and ("coder", 4) in seen
    assert 3 in run.dependency_skipped


def test_default_deps_fn_raises_instead_of_returning_empty(monkeypatch):
    import github_client

    def boom(*a, **k):
        raise RuntimeError("net")

    monkeypatch.setattr(github_client, "get_issue_live", boom)
    fn = dr._default_deps(DispatchRun(run_id="x", sprint_label="s", tickets=[], repo="o/r"))
    import pytest
    with pytest.raises(RuntimeError):
        fn(5)
