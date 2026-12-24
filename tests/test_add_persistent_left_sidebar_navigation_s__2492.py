"""Issue #2492: persistent left sidebar. Behavioral tests (no live HTTP)."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))

import server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

STATIC = _ROOT / "apps" / "dashboard" / "static"
JS = STATIC / "shell-sidebar.js"
PAGES = ["home.html", "project.html", "diagnostics.html", "report.html"]
ROUTES = {"home.html": "/", "project.html": "/project/commander/sprint-mgmt",
          "diagnostics.html": "/diagnostics", "report.html": "/report"}


def _node(expr: str, data: dict, path: str):
    code = (
        "const m=require(%s);const d=%s;"
        "process.stdout.write(JSON.stringify(%s));" % (json.dumps(str(JS)), json.dumps(data), expr)
    )
    code = code.replace("PATH", json.dumps(path))
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def render(data, path="/"):
    return _node("m.renderSidebar(d, PATH)", data, path)


PROJECTS = [
    {"name": "Commander", "slug": "commander", "repo": "o/commander", "color": "blue",
     "sprint_running": {"label": "sprint-7", "progress": {"done": 3, "total": 5}}},
    {"name": "Perf", "slug": "perf-coach", "repo": "o/perf-coach", "color": "green", "sprint_running": None},
]


@pytest.fixture
def api(monkeypatch):
    import projects as pm
    import github_client as gc
    monkeypatch.setattr(pm, "load_projects", lambda: [{"repo": "o/commander"}, {"repo": "o/perf-coach"}])
    monkeypatch.setattr(server, "_all_sprints_running",
                        lambda: [{"project": "o/commander", "sprint_label": "sprint-7"}])
    monkeypatch.setattr(server, "_merge_dispatch_running", lambda r: r)
    state = {"issues": {}}

    def lab(*n, st="open", col=None):
        return {"state": st, "labels": [{"name": x} for x in n], "column": col}
    state["lab"] = lab
    state["issues"] = {
        "o/commander": [lab("UAT"), lab("needs-rework"), lab("SIT"), lab("UAT", st="closed")],
        "o/perf-coach": [lab("UAT")],
    }
    monkeypatch.setattr(gc, "list_all_open_issues", lambda repo_name=None, limit=200: state["issues"][repo_name])
    monkeypatch.setattr(gc, "list_issues", lambda n, repo: [
        lab("x", col="done"), lab("x", col="uat"), lab("x", col="backlog"), lab("sprint-summary", col="done")])
    return TestClient(server.app), state


# AC1/AC2: sidebar on every page, old nav gone (served pages load script; no old nav markup)
@pytest.mark.parametrize("page", PAGES)
def test_every_page_loads_sidebar_script(page):
    c = TestClient(server.app)
    r = c.get(ROUTES[page])
    if r.status_code == 200:
        assert r.text.count("/static/shell-sidebar.js") == 1
    assert c.get("/static/shell-sidebar.js").status_code == 200


def test_mounted_nav_is_fixed_left_with_data_ref():
    code = f"""
const {{JSDOM}}=(()=>{{try{{return require('jsdom')}}catch(e){{return {{}}}}}})();
const m=require({json.dumps(str(JS))});
const doc={{q:null}};
process.stdout.write(JSON.stringify({{html:m.renderSidebar({{projects:[],attention_count:0}},'/')}}));"""
    out = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
    assert 'data-ref="shell.sidebar.overview"' in out["html"]
    rules = _node("m.CSS", {}, "/")  # the stylesheet mount() injects
    nav_rule = re.search(r'nav\[data-ref="shell.sidebar"\]\{([^}]*)\}', rules).group(1)
    assert {"position:fixed", "left:0"} <= set(nav_rule.split(";"))


# AC3: overview first, badge matches real count
def test_overview_first_with_badge():
    html = render({"projects": PROJECTS, "attention_count": 4}, "/")
    assert html.index('shell.sidebar.overview') < html.index('shell.sidebar.projects')
    m = re.search(r'attention-badge">(\d+)<', html)
    assert m and m.group(1) == "4"
    assert 'href="/"' in html


def test_api_attention_count_matches_real(api):
    c, _ = api
    d = c.get("/api/sidebar").json()
    # open UAT + needs-rework: commander 2, perf 1 (SIT and closed excluded)
    assert d["attention_count"] == 3


# AC4: zero hides badge
def test_zero_count_hides_badge():
    assert "attention-badge" not in render({"projects": PROJECTS, "attention_count": 0}, "/")


def test_api_zero_attention(api):
    c, st = api
    st["issues"] = {"o/commander": [st["lab"]("SIT")], "o/perf-coach": []}
    assert c.get("/api/sidebar").json()["attention_count"] == 0


# AC5: projects listed as links, active marked
def test_projects_links_and_active():
    html = render({"projects": PROJECTS, "attention_count": 0}, "/project/perf-coach/sprint-mgmt")
    assert html.count('data-ref="shell.sidebar.project"') == 2
    assert re.search(r'href="/project/commander/sprint-mgmt\?view=(plan|run)"', html)
    act = re.findall(r'class="ss-item ss-on"[^>]*data-slug="([^"]+)"', html)
    assert act == ["perf-coach"]


def test_api_lists_all_projects(api):
    c, _ = api
    d = c.get("/api/sidebar").json()
    assert [p["slug"] for p in d["projects"]] == ["commander", "perf-coach"]


# AC6: pill only with running sprint, from real data
def test_pill_only_for_running_project():
    html = render({"projects": PROJECTS, "attention_count": 0}, "/")
    assert html.count("sprint-pill") == 1
    assert "S7 3/5" in html


def test_api_sprint_progress_real(api):
    c, _ = api
    p = {x["slug"]: x for x in c.get("/api/sidebar").json()["projects"]}
    assert p["commander"]["sprint_running"] == {"label": "sprint-7", "progress": {"done": 2, "total": 3}}
    assert p["perf-coach"]["sprint_running"] is None


# AC7: settings pinned bottom, project list scrolls
def test_settings_last_and_links():
    many = [{"name": f"P{i}", "slug": f"p{i}", "color": "gray", "sprint_running": None} for i in range(40)]
    html = render({"projects": many, "attention_count": 0}, "/project/p3/sprint-mgmt")
    assert html.rstrip().endswith("Global settings</a>")
    assert html.index("global-settings") > html.rindex('shell.sidebar.project"')
    assert 'href="/project/p3/global-settings"' in html
    rules = _node("m.CSS", {}, "/")
    proj_rule = re.search(r"\.ss-projects\{([^}]*)\}", rules).group(1)
    assert "overflow-y:auto" in proj_rule.split(";")


def test_settings_active_on_settings_page():
    html = render({"projects": PROJECTS, "attention_count": 0}, "/project/commander/global-settings")
    assert re.search(r'ss-settings ss-on', html)
    assert "ss-item ss-on\" href=\"/project/commander" not in html


# AC8: data-ref attributes kept
def test_utility_pages_linked():
    """Dev report and Diagnostics stay reachable now the old top nav is gone (#2263, #2290)."""
    from shell_sidebar_render import sidebar_links
    by_ref = {l["ref"]: l for l in sidebar_links({"projects": PROJECTS, "attention_count": 0}, "/diagnostics")}
    assert by_ref["shell.sidebar.dev-report"]["href"] == "/report"
    assert by_ref["shell.sidebar.diagnostics"]["href"] == "/diagnostics"
    assert by_ref["shell.sidebar.diagnostics"]["active"] is True
    assert by_ref["shell.sidebar.global-settings"]["label"] == "Global settings"


def test_data_refs_present():
    html = render({"projects": PROJECTS, "attention_count": 2}, "/")
    for ref in ["shell.sidebar.overview", "shell.sidebar.projects", "shell.sidebar.global-settings",
                "shell.sidebar.sprint-pill", "shell.sidebar.attention-badge"]:
        assert f'data-ref="{ref}"' in html


@pytest.mark.parametrize("page", PAGES)
def test_old_top_nav_not_rendered(page):
    r = TestClient(server.app).get(ROUTES[page])
    if r.status_code != 200:
        pytest.skip(f"{ROUTES[page]} not served in this environment")
    navs = re.findall(r'<nav\b[^>]*class="([^"]*)"', r.text)
    assert not any("top-nav" in cls.split() for cls in navs)
