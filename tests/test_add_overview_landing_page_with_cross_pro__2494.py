"""Issue #2494: Overview landing page + cross-project Needs attention. No live HTTP."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))

import server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

sys.path.insert(0, str(_ROOT / "tests"))
from shell_sidebar_render import render as sidebar_render  # noqa: E402

JS = _ROOT / "apps" / "dashboard" / "static" / "src" / "overview" / "needs-attention.js"
AC = "## Acceptance Criteria\n- [ ] x"


def issue(n, *labels, body=AC, title="t"):
    return {"number": n, "title": title, "state": "open", "body": body,
            "labels": [{"name": x} for x in labels]}


@pytest.fixture
def env(monkeypatch):
    import projects as pm, github_client as gc, db
    import routers.overview as ov
    st = {"projects": [{"repo": "o/alpha"}, {"repo": "o/beta"}],
          "issues": {}, "life": []}
    monkeypatch.setattr(pm, "load_projects", lambda: st["projects"])

    def fetch(repo):
        v = st["issues"][repo]
        if isinstance(v, Exception):
            raise v
        return v
    monkeypatch.setattr(gc, "cached_open_issues_with_body", fetch)
    monkeypatch.setattr(db, "list_sprints_lifecycle", lambda: st["life"])
    return st, TestClient(server.app)


def get(c):
    r = c.get("/api/overview/attention")
    assert r.status_code == 200
    return r.json()


def test_root_serves_overview_not_home(env):
    _, c = env
    html = c.get("/").text
    assert 'data-ref="overview.root"' in html
    assert 'data-ref="overview.needs-attention"' in html
    assert 'data-ref="overview.header"' in html


def test_sidebar_overview_entry_links_root_and_active(env):
    out = sidebar_render({"projects": []}, "/")
    assert 'href="/"' in out and 'data-ref="shell.sidebar.overview"' in out
    assert "ss-on" in out.split('data-ref="shell.sidebar.overview"')[0].rsplit("<a", 1)[1]


def test_bundle_exposes_overview(env):
    _, c = env
    js = c.get("/static/dist/bundle.js").text
    assert "commanderOverview" in js and "overview.needs-attention" in js


def test_failed_ticket_rows_with_open_log_and_retry(env):
    st, c = env
    st["issues"] = {"o/alpha": [issue(5, "needs-rework", "sprint-3", title="boom")], "o/beta": []}
    rows = get(c)["rows"]
    assert len(rows) == 1 and rows[0]["kind"] == "failed"
    r = rows[0]
    acts = {a["type"]: a for a in r["actions"]}
    assert set(acts) == {"open_log", "retry"}
    assert "alpha" in acts["open_log"]["href"] and "ticket=5" in acts["open_log"]["href"]
    assert acts["retry"]["url"] == "/api/sprints/sprint-3/retry-child"
    assert acts["retry"]["body"] == {"project": "o/alpha", "tickets": [5]}


def test_ready_to_merge_row(env):
    st, c = env
    st["issues"] = {"o/alpha": [issue(1, "sprint-4")], "o/beta": []}
    st["life"] = [{"project": "o/alpha", "label": "sprint-4", "state": "ready_to_merge"}]
    r = get(c)["rows"][0]
    assert r["kind"] == "ready_to_merge" and r["actions"][0]["label"] == "Finish"
    assert "alpha" in r["href"] and "sprint-4" in r["href"]


def test_uat_waiting_row(env):
    st, c = env
    st["issues"] = {"o/alpha": [issue(1, "sprint-4", "UAT")], "o/beta": []}
    r = get(c)["rows"][0]
    assert r["kind"] == "uat_waiting" and r["actions"][0]["label"] == "Sign off"
    assert "sprint-4" in r["href"]


def test_not_ready_row(env):
    st, c = env
    st["issues"] = {"o/alpha": [issue(1, "sprint-9", body="no criteria here")], "o/beta": []}
    r = get(c)["rows"][0]
    assert r["kind"] == "not_ready" and r["actions"][0]["label"] == "Fix readiness"
    assert "preflight-fix" in r["href"] and "sprint-9" in r["href"] and "alpha" in r["href"]


def test_sprint_in_at_most_one_row_precedence(env):
    st, c = env
    st["issues"] = {"o/alpha": [issue(1, "sprint-4", "UAT", body="bad"), issue(2, "sprint-4", body="bad")],
                    "o/beta": []}
    st["life"] = [{"project": "o/alpha", "label": "sprint-4", "state": "ready_to_merge"}]
    rows = get(c)["rows"]
    assert [r["kind"] for r in rows] == ["ready_to_merge"]
    st["life"] = []
    rows = get(c)["rows"]
    assert [r["kind"] for r in rows] == ["uat_waiting"]


def test_multi_project_rows_route_to_own_project(env):
    st, c = env
    st["issues"] = {"o/alpha": [issue(5, "needs-rework", "sprint-1")],
                    "o/beta": [issue(8, "needs-rework", "sprint-2"), issue(9, "sprint-6", "UAT")]}
    rows = get(c)["rows"]
    assert {r["repo"] for r in rows} == {"o/alpha", "o/beta"}
    for r in rows:
        assert f"/project/{r['slug']}/" in r["href"]
        assert (str(r["ticket"]) in r["href"]) if r["ticket"] else (r["sprint"] in r["href"])
    assert [r["kind"] for r in rows] == ["failed", "failed", "uat_waiting"]


def test_empty(env):
    st, c = env
    st["issues"] = {"o/alpha": [], "o/beta": []}
    assert get(c) == {"count": 0, "rows": []}


def test_unreadable_project_is_skipped(env):
    st, c = env
    st["projects"].append({"repo": "o/gone"})
    st["issues"] = {"o/alpha": [issue(5, "needs-rework", "sprint-1")], "o/beta": [],
                    "o/gone": RuntimeError("deleted")}
    d = get(c)
    assert d["count"] == 1 and d["rows"][0]["repo"] == "o/alpha"


def test_rows_change_with_data(env):
    st, c = env
    st["issues"] = {"o/alpha": [issue(5, "needs-rework", "sprint-1", title="AAA")], "o/beta": []}
    a = get(c)["rows"][0]
    st["issues"]["o/alpha"] = [issue(77, "needs-rework", "sprint-1", title="BBB")]
    b = get(c)["rows"][0]
    assert a["ticket"] == 5 and b["ticket"] == 77 and b["title"] == "BBB"


def node(expr, data):
    code = ("import(%s).then(m=>{const d=%s;process.stdout.write(JSON.stringify(%s))})"
            % (json.dumps("file://" + str(JS)), json.dumps(data), expr))
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_js_order_group_and_empty_state():
    rows = [{"kind": "not_ready", "project": "b", "sprint": "sprint-2"},
            {"kind": "failed", "project": "b", "sprint": "sprint-1", "ticket": 9},
            {"kind": "failed", "project": "a", "sprint": "sprint-1", "ticket": 3}]
    o = node("m.orderRows(d)", rows)
    assert [(r["kind"], r["project"]) for r in o] == [("failed", "a"), ("failed", "b"), ("not_ready", "b")]
    assert [g["kind"] for g in node("m.groupRows(d)", rows)] == ["failed", "not_ready"]
    assert "overview.needs-attention.empty" in node("m.listHtml(d)", [])


def test_js_html_escapes_and_href_and_chips():
    row = {"id": "x", "kind": "failed", "project": "<b>", "ticket": 1, "title": "t", "href": "/project/p/x",
           "actions": [{"type": "retry", "label": "Retry"}]}
    h = node("m.listHtml(d)", [row])
    assert "&lt;b&gt;" in h and 'href="/project/p/x"' in h and 'data-action="retry"' in h
    assert node("m.rowHref(d)", row) == "/project/p/x"
    assert "overview.usage-empty" in node("m.usageChipsHtml(d)", {"providers": {}})
    chips = node("m.usageChipsHtml(d)", {"providers": {"claude": {"total": 5}, "ica": {"total": 7}}})
    assert chips.count('data-ref="overview.usage-chip"') == 2
