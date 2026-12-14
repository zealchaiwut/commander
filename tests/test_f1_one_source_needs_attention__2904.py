"""Issue #2904 — one GitHub-backed source for needs attention."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))

import server as srv  # noqa: E402
import db  # noqa: E402
import projects  # noqa: E402
import github_client  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from routers import counts_service, overview, sidebar  # noqa: E402
from services.sprint_manager import sprint_state  # noqa: E402

CMD = "zealchaiwut/commander"
LOOK = "zealchaiwut/lookout"
PROJ = [{"repo": CMD, "name": "Commander", "icon": "x", "color": "blue", "active_sprints": {}},
        {"repo": LOOK, "name": "Lookout", "icon": "x", "color": "red", "active_sprints": {}}]


def _iss(n, labels, body="## Acceptance Criteria\n- x"):
    return {"number": n, "title": f"t{n}", "state": "open", "body": body,
            "created_at": "2026-12-01T00:00:00Z", "labels": [{"name": x} for x in labels]}


def _life(project, label, state):
    return {"project": project, "label": label, "state": state, "created_at": "2026-12-01T00:00:00Z"}


ISSUES = {
    CMD: [
        _iss(10, ["sprint-1022", "needs-rework"]),          # retried in finished child
        _iss(20, ["sprint-1030", "UAT"]),                    # genuine uat_waiting
        _iss(21, ["sprint-1031", "backlog"], body="no ac"),  # genuine not_ready
        _iss(22, ["sprint-1032", "backlog"], body="no ac"),  # running -> never not_ready
    ],
    LOOK: [],
}
LIFE = [
    _life(CMD, "sprint-1022", "failed"), _life(CMD, "sprint-1022.1", "completed"),
    _life(CMD, "sprint-1024", "failed"),                     # 0 open tickets
    _life(CMD, "sprint-1030", "draft"), _life(CMD, "sprint-1031", "draft"),
    _life(CMD, "sprint-1032", "running"),
    _life(LOOK, "sprint-14", "failed"),                      # 0 open tickets
]


class _Ctx:
    def __enter__(self):
        self.ps = [
            patch.object(projects, "load_projects", lambda: [dict(p) for p in PROJ]),
            patch.object(github_client, "cached_open_issues_with_body",
                         lambda repo: [dict(i) for i in ISSUES[repo]]),
            patch.object(db, "list_sprints_lifecycle", lambda *a, **k: [dict(r) for r in LIFE]),
            patch.object(github_client, "peek_merged_sprint_branches", lambda repo: set()),
            patch.object(sprint_state, "running_sprints",
                         lambda repo: [{"sprint_label": "sprint-1032"}] if repo == CMD else []),
            patch.object(srv, "_merge_dispatch_running", lambda x: []),
            patch.object(srv, "_all_sprints_running", lambda: []),
            patch.object(sidebar, "_uat_pending_repos", lambda p: set()),
        ]
        for p in self.ps:
            p.start()
        return TestClient(srv.app)

    def __exit__(self, *a):
        for p in self.ps:
            p.stop()


def _sprints(rows):
    return {(r["repo"], r["sprint"]) for r in rows}


def test_excluded_sprints_1022_1024_lookout_14():
    with _Ctx():
        s = _sprints(overview.collect_attention_rows())
    for excluded in [(CMD, "sprint-1022"), (CMD, "sprint-1024"), (LOOK, "sprint-14")]:
        assert excluded not in s
    assert (CMD, "sprint-1030") in s and (CMD, "sprint-1031") in s


def test_running_sprint_never_not_ready():
    with _Ctx():
        rows = overview.collect_attention_rows()
    assert not [r for r in rows if r["sprint"] == "sprint-1032" and r["kind"] == "not_ready"]


def test_five_consumers_same_count():
    with _Ctx() as c:
        expected = len(overview.collect_attention_rows())
        assert expected == 2
        att = c.get("/api/overview/attention").json()
        side = c.get("/api/sidebar").json()
        hist = counts_service.needs_attention_count(None)
        hist_repo = counts_service.needs_attention_count(CMD)
        status = overview.collect_attention_rows()
        from routers import status_projects
        st = status_projects._needs_attention(CMD, Path("/nonexistent"))
    assert att["count"] == att["needs_attention_count"] == len(att["rows"]) == expected
    assert side["attention_count"] == expected
    assert hist == expected == hist_repo
    assert st["count"] == expected
    assert len(status) == expected


def test_items_have_age_and_action():
    with _Ctx() as c:
        rows = c.get("/api/overview/attention").json()["rows"]
    assert rows
    for r in rows:
        assert r.get("actions"), r
        assert any(k in r for k in ("age", "created_at", "age_seconds")), r
