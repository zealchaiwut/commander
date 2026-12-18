"""Issue #2839: Overview Needs attention first, rich rows, badge equals list. No live HTTP."""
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

JS = _ROOT / "apps" / "dashboard" / "static" / "src" / "overview" / "needs-attention.js"
AC = "## Acceptance Criteria\n- [ ] x"


def issue(n, *labels, body=AC):
    return {"number": n, "title": f"t{n}", "state": "open", "body": body,
            "labels": [{"name": x} for x in labels]}


@pytest.fixture
def env(monkeypatch):
    import projects as pm, github_client as gc, db
    issues = [
        issue(11, "sprint-1", "needs-rework"),
        issue(21, "sprint-2"),
        issue(31, "sprint-3", "UAT"),
        issue(41, "sprint-4", body="no criteria here"),
    ]
    monkeypatch.setattr(pm, "load_projects", lambda: [{"repo": "o/alpha"}])
    monkeypatch.setattr(gc, "cached_open_issues_with_body", lambda repo: issues)
    monkeypatch.setattr(gc, "list_all_open_issues", lambda repo_name=None: issues)
    monkeypatch.setattr(gc, "list_issues", lambda *a, **k: [])
    monkeypatch.setattr(db, "list_sprints_lifecycle", lambda: [
        {"project": "o/alpha", "label": "sprint-2", "state": "ready_to_merge"}])
    return TestClient(server.app)


def run_node(code: str):
    out = subprocess.run(["node", "--input-type=module", "-e", code],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_four_types_in_severity_order(env):
    d = env.get("/api/overview/attention").json()
    assert [r["type"] for r in d["rows"]] == ["failed", "merge", "uat", "not_ready"]
    for r in d["rows"]:
        assert r["project"] and r["sprint"] and r["reason"] is not None and "created_at" in r
    # render through the real JS with this payload
    res = run_node(f"""
import {{ listHtml }} from {json.dumps(JS.as_uri())};
const d = {json.dumps(d)};
console.log(JSON.stringify(listHtml(d.rows)));
""")
    html = res
    pills = [html.index(t) for t in (">Failed<", ">Merge<", ">UAT<", ">Not ready<")]
    assert pills == sorted(pills)
    for color in ("#FEE2E2", "#DCFCE7", "#DBEAFE", "#FEF3C7"):
        assert color in html
    for label in ("Open log", "Retry", "Finish", "Open UAT", "Sign off", "Fix readiness"):
        assert f">{label}<" in html


def test_sidebar_badge_equals_list_length(env):
    rows = env.get("/api/overview/attention").json()["rows"]
    assert len(rows) == 4
    assert env.get("/api/sidebar").json()["attention_count"] == len(rows)


def test_needs_attention_before_projects_in_dom(env):
    html = env.get("/").text
    a = html.index('data-ref="overview.needs-attention"')
    p = html.index('data-ref="overview.projects-table"')
    e = html.index('data-ref="overview.environments"')
    assert a < p < e


def test_endpoint_returns_failed_and_merge_items(env):
    types = {r["type"] for r in env.get("/api/overview/attention").json()["rows"]}
    assert {"failed", "merge"} <= types


def test_header_summary_three_counts(env):
    d = env.get("/api/overview/attention").json()
    assert set(d["summary"]) >= {"projects", "running", "attention"}
    assert d["summary"]["projects"] == 1 and d["summary"]["attention"] == 4
    text = run_node(f"""
import {{ summaryText }} from {json.dumps(JS.as_uri())};
console.log(JSON.stringify(summaryText({json.dumps(d['summary'])})));
""")
    assert text == f"1 projects, {d['summary']['running']} running, 4 need attention"
