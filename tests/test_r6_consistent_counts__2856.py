"""Issue #2856 — one source for counts across History, Overview and sidebar."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))

import server as srv  # noqa: E402
import db  # noqa: E402
import projects  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from routers import counts_service, overview, sidebar, sprint_history  # noqa: E402

REPO = "zealchaiwut/commander"
SPRINT = "sprint-9"


def _issue(n, labels):
    return {"number": n, "title": f"t{n}", "state": "open",
            "labels": [{"name": x} for x in labels + [SPRINT]]}


# 2 done-ish (one done, one UAT), 1 SIT, 1 backlog, plus a summary that must be excluded
ISSUES = [{**_issue(1, []), "state": "closed"}, _issue(2, ["UAT"]), _issue(3, ["SIT"]), _issue(4, ["backlog"]),
          _issue(5, ["sprint-summary"])]
ROWS = [{"repo": REPO, "kind": "failed"}, {"repo": REPO, "kind": "uat_waiting"},
        {"repo": "o/other", "kind": "not_ready"}]
RUN = {"project": REPO, "sprint_label": SPRINT}
PROJ = [{"repo": REPO, "name": "Commander", "icon": "x", "color": "blue", "active_sprints": {}}]


def _client():
    return TestClient(srv.app)


def _patches():
    return [
        patch.object(overview, "collect_attention_rows", lambda: list(ROWS)),
        patch.object(sidebar, "_collect_attention_rows", lambda: list(ROWS)),
        patch.object(db, "get_mirrored_issues", lambda repo: [dict(i) for i in ISSUES]),
        patch.object(projects, "load_projects", lambda: [dict(p) for p in PROJ]),
        patch.object(srv, "_merge_dispatch_running", lambda x: [dict(RUN)]),
        patch.object(srv, "_all_sprints_running", lambda: []),
        patch.object(sidebar, "_uat_pending_repos", lambda p: set()),
    ]


class _Ctx:
    def __enter__(self):
        self.ps = _patches()
        for p in self.ps:
            p.start()
        return _client()

    def __exit__(self, *a):
        for p in self.ps:
            p.stop()


def test_r6_consistent_counts__same_numbers_on_all_api_surfaces():
    with _Ctx() as c:
        side = c.get("/api/sidebar").json()
        att = c.get("/api/overview/attention").json()
        proj = c.get("/api/overview/projects")
        hist_attention = counts_service.needs_attention_count(None)
    assert proj.status_code == 200
    prog = side["projects"][0]["sprint_running"]["progress"]
    # done + UAT is the numerator; the sprint-summary ticket is not work
    assert prog == {"done": 2, "total": 4}
    row = next(r for r in proj.json()["projects"] if r["repo"] == REPO)
    assert row["progress"] == prog
    assert row["counts"]["done"] == prog["done"] and row["counts"]["total"] == prog["total"]
    assert side["attention_count"] == att["needs_attention_count"] == att["count"] == hist_attention == 3
    assert side["projects"][0]["needs_attention_count"] == att["needs_attention_by_repo"][REPO] == 2


def test_r6_consistent_counts__needs_attention_badge_equals_list_rows():
    with _Ctx() as c:
        att = c.get("/api/overview/attention").json()
        side = c.get("/api/sidebar").json()
        assert counts_service.needs_attention_count(REPO) == 2
    assert att["needs_attention_count"] == len(att["rows"])
    assert side["attention_count"] == len(att["rows"])


def test_r6_consistent_counts__history_all_is_api_total_not_page_size():
    page = {"sprints": [], "offset": 0,
            "limit": 2, "total": 7}
    with _Ctx() as c, patch.object(sprint_history.sprint_history_service, "get_sprint_history",
                                   lambda **k: dict(page)), \
            patch.object(sprint_history.sprint_reconcile_service, "reconcile_project_background",
                         lambda *a, **k: None):
        body = c.get("/api/sprints/history?limit=2").json()
    assert len(body["sprints"]) == 0 < body["history_total"]
    assert body["history_total"] == 7 == body["total"]
    assert body["needs_attention_count"] == 3
