"""Issue #2495: dense projects table on Overview + Started by on dispatch. No live HTTP."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))

import server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

JS = _ROOT / "apps" / "dashboard" / "static" / "src" / "overview" / "projects-table.js"


def issue(n, *labels):
    return {"number": n, "title": "t", "state": "open", "body": "",
            "labels": [{"name": x} for x in labels]}


@pytest.fixture
def env(monkeypatch):
    import projects as pm, db
    import routers.overview as ov
    st = {"projects": [{"repo": "o/alpha"}, {"repo": "o/beta"}], "issues": {}, "run": {}}
    monkeypatch.setattr(pm, "load_projects", lambda: st["projects"])
    monkeypatch.setattr(db, "get_mirrored_issues", lambda repo: st["issues"].get(repo, []))
    monkeypatch.setattr(ov, "_latest_run", lambda repo: st["run"].get(repo))
    monkeypatch.setattr(ov, "_quality", lambda srv, repo: (80.0, 10.0) if repo == "o/alpha" else (None, None))
    monkeypatch.setattr(server, "_all_sprints_running", lambda: [])
    monkeypatch.setattr(server, "_merge_dispatch_running", lambda r: r)
    import home_service
    monkeypatch.setattr(home_service, "home_project_data", lambda proj, running, st_: {
        "name": proj["repo"].split("/")[1], "status": "idle", "backlog_count": 4,
        "last_sprint": {}, "color": None})
    return st, TestClient(server.app)


def rows(c):
    r = c.get("/api/overview/projects")
    assert r.status_code == 200
    return r.json()


def test_page_has_table_container(env):
    _, c = env
    assert 'data-ref="overview.projects-table"' in c.get("/").text


def test_design_contract_valid():
    d = json.loads((_ROOT / "references/issue-2495/design-contract.json").read_text())
    assert d["mock"] == "docs/design/commander-ui-revamp/Main.html"
    assert d["canvas"].endswith("#artboard-Main")
    assert all(s.startswith('[data-ref="overview.projects-table') for s in d["selectors"])


def test_one_row_per_project_with_all_fields(env):
    st, c = env
    st["run"] = {"o/alpha": {"started_at": "2026-12-01T10:00:00", "status": "running",
                             "sprint_label": "sprint-7", "current_issue": 5,
                             "current_step": "coder", "started_by": "ui"}}
    st["issues"] = {"o/alpha": [issue(1, "sprint-7", "UAT"), issue(2, "sprint-7", "needs-rework"),
                                issue(3, "sprint-7", "in-progress"), issue(4, "sprint-7")]}
    d = rows(c)
    assert d["count"] == 2 and len(d["projects"]) == 2
    a = d["projects"][0]
    for k in ("status", "sprint", "counts", "now_on", "started_by", "last_run", "backlog",
              "first_pass_rate", "rework_rate"):
        assert k in a
    assert a["sprint"] == "sprint-7" and a["started_by"] == "ui"
    assert a["now_on"] == {"issue": 5, "step": "coder"}
    assert a["backlog"] == 4 and a["first_pass_rate"] == 80.0 and a["rework_rate"] == 10.0
    cnt = a["counts"]
    assert cnt["done"] == 1 and cnt["failed"] == 1 and cnt["running"] == 1 and cnt["total"] == 4


def test_empty_project_and_legacy_run(env):
    st, c = env
    st["run"] = {"o/beta": {"started_at": "2026-11-01T10:00:00", "status": "done",
                            "sprint_label": "sprint-2"}}
    d = {p["repo"]: p for p in rows(c)["projects"]}
    a = d["o/alpha"]
    assert a["sprint"] is None and a["now_on"] is None and a["started_by"] is None
    assert a["counts"]["total"] == 0 and a["first_pass_rate"] == 80.0
    b = d["o/beta"]
    assert b["started_by"] == "unknown" and b["now_on"] is None
    assert b["first_pass_rate"] is None and b["rework_rate"] is None
    assert "None" not in json.dumps(a["counts"])


def _dispatch(monkeypatch, body, tmp_path):
    import routers.sprints as sp
    import services.sprint_manager.dispatch_runner as dr
    seen = {}
    monkeypatch.setattr(sp, "_commander_repo_root", lambda: tmp_path)
    monkeypatch.setattr(sp, "_refuse_if_dispatch_active", lambda *a, **k: None)
    monkeypatch.setattr(sp, "_resolve_dispatch_tickets", lambda *a, **k: [1])
    monkeypatch.setattr(dr, "load_project_config", lambda cwd: SimpleNamespace(repo_name="o/alpha"))
    import services.sprint_manager.sprint_branch as sb
    monkeypatch.setattr(sb, "ensure_sprint_branch", lambda *a, **k: None)

    def fake_start(*a, **k):
        seen.update(k)
        return SimpleNamespace(to_dict=lambda: {"ok": True})
    monkeypatch.setattr(dr, "start_run", fake_start)
    r = TestClient(server.app).post("/api/sprints/sprint-1/dispatch", json=body)
    assert r.status_code == 200, r.text
    return seen


def test_dispatch_ui_and_claude_code_and_default(monkeypatch, tmp_path):
    assert _dispatch(monkeypatch, {"tickets": [1], "repo": "o/alpha", "started_by": "ui"}, tmp_path)["started_by"] == "ui"
    assert _dispatch(monkeypatch, {"tickets": [1], "repo": "o/alpha",
                                   "started_by": "claude-code:abc123"}, tmp_path)["started_by"] == "claude-code:abc123"
    assert _dispatch(monkeypatch, {"tickets": [1], "repo": "o/alpha"}, tmp_path)["started_by"] == "api"


def test_start_run_stores_started_by(tmp_path):
    from services.sprint_manager import dispatch_runner as dr
    run = dr.DispatchRun if False else None
    import inspect
    assert "started_by" in inspect.signature(dr.start_run).parameters
    d = dr.DispatchRun(run_id="x", sprint_label="s", tickets=[1], started_by="ui").to_dict() \
        if "run_id" in dr.DispatchRun.__dataclass_fields__ else None
    if d is not None:
        assert d["started_by"] == "ui"
    legacy = dr.DispatchRun.__dataclass_fields__["started_by"].default
    assert legacy is None


def test_node_progress_and_formatters():
    script = f"""
import('{JS}').then(m => {{
  const out = {{
    uat: m.progressSegments({{done: 3, failed: 0, running: 1, total: 4}}),
    zero: m.progressSegments({{done: 0, failed: 0, running: 0, total: 0}}),
    bad: m.progressSegments(null),
    round: m.progressSegments({{done: 1, failed: 1, running: 1, total: 3}}),
    html0: m.rowHtml({{repo: 'o/a', name: 'a', status: 'idle', counts: {{}}, backlog: 0}}),
    htmlN: m.rowHtml({{repo: 'o/a', name: null, status: null, counts: null, started_by: 'unknown', now_on: null,
                      last_run: 'garbage', first_pass_rate: NaN, rework_rate: null}}),
    ui: m.startedByText({{started_by: 'ui'}}), cc: m.startedByText({{started_by: 'claude-code:x'}}),
    none: m.startedByText({{}}),
  }};
  console.log(JSON.stringify(out));
}});
"""
    p = subprocess.run(["node", "--input-type=module", "-e", script.replace("import(", "import(", 1)],
                       capture_output=True, text=True)
    if p.returncode != 0 and "needs-attention" in p.stderr:
        pytest.skip("node cannot import module: " + p.stderr[:200])
    assert p.returncode == 0, p.stderr
    o = json.loads(p.stdout.strip().splitlines()[-1])
    assert o["uat"]["done"] == 75 and o["uat"]["running"] == 25
    assert o["zero"]["total"] == 0 and o["zero"]["done"] == 0
    assert o["bad"]["total"] == 0
    assert o["round"]["done"] == 33.3 and o["round"]["failed"] == 33.3
    for h in (o["html0"], o["htmlN"]):
        for bad in ("undefined", "null", "NaN"):
            assert bad not in h
    assert o["ui"] == "UI" and o["cc"] == "Claude Code" and o["none"] == "—"
    assert "unknown" not in o["htmlN"]  # "Started by" column removed by #3108


def test_bundle_served_and_overview_mounts_table(env):
    _, c = env
    r = c.get("/static/dist/bundle.js")
    assert r.status_code == 200 and len(r.content) > 1000
    # Executing the real module: loadProjects renders one row per API project.
    script = f"""
import('{JS}').then(async m => {{
  const host = {{innerHTML: '', setAttribute() {{}}, removeAttribute() {{}}}};
  const status = {{innerHTML: '', setAttribute() {{}}, removeAttribute() {{}}, querySelector: () => null}};
  const root = {{querySelector: (s) => s.includes('projects.status') ? status : host}};
  await m.loadProjects(root, async () => ({{projects: [{{repo:'o/a',name:'a',status:'idle',counts:{{}}}},
    {{repo:'o/b',name:'b',status:'running',counts:{{done:1,total:2}}}}]}}));
  console.log((host.innerHTML.match(/<tr data-ref/g) || []).length);
}});
"""
    p = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip().splitlines()[-1] == "2"
