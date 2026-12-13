"""Issue #2859 — remove Brain tab + Clean up / Plan next buttons."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from _inproc_client import inproc_client  # noqa: E402


def _node(js: str) -> str:
    r = subprocess.run(["node", "--input-type=module", "-e", js], cwd=ROOT,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def test_ac1_tab_bar_plan_run_history_more_menu():
    out = _node("""
globalThis.document={addEventListener(){},getElementById:()=>null,querySelectorAll:()=>[],querySelector:()=>null};
const n=await import('./apps/dashboard/static/src/shell/nav.js');
console.log(JSON.stringify(n.MORE_TABS));""")
    more = __import__("json").loads(out)
    assert "brain" not in more
    assert {"tickets", "deploy", "settings"} <= set(more)
    # rendered page: tab bar order + More menu entries
    with inproc_client() as c:
        r = c.get("/project.html")
    html = r.text if r.status_code == 200 else (ROOT / "apps/dashboard/static/project.html").read_text()
    p = html.index('id="stab-plan"')
    order = [html.index(f'id="{i}"', p) for i in ("stab-plan", "stab-run", "stab-history", "stab-group-more")]
    assert order == sorted(order)
    menu = html[order[-1]:order[-1] + 2500]
    for label in ("Issues", "Deploy", "Settings"):
        assert label in menu


def test_ac2_no_brain_tab_and_no_buttons_rendered():
    html = (ROOT / "apps/dashboard/static/project.html").read_text()
    with inproc_client() as c:
        r = c.get("/project.html")
        if r.status_code == 200:
            html = r.text
    for needle in ('id="stab-brain"', 'smgmt-plan-next-btn', 'Clean up empty', 'onclick="smgmtPlanNext', 'id="tab-brain"'):
        assert needle not in html, needle
    # Brain is no longer a valid tab to switch to
    out = _node("""
globalThis.document={addEventListener(){},getElementById:()=>null,querySelectorAll:()=>[],querySelector:()=>null};
const n=await import('./apps/dashboard/static/src/shell/nav.js');
console.log(n.MORE_TABS.includes('brain'));""")
    assert out == "false"


def test_ac3_removed_routes_404_kept_routes_respond():
    with inproc_client() as c:
        assert c.get("/api/brain/search?q=x").status_code == 404
        assert c.get("/api/brain/panels").status_code == 404
        assert c.post("/api/sprints/cleanup-empty", json={"project": "a/b"}).status_code in (404, 405)
        assert c.get("/api/health").status_code == 200
        # plan-next is kept: route exists (422 validation / non-404 handler response)
        r = c.post("/api/sprints/plan-next", json={})
        assert not (r.status_code == 404 and r.json().get("detail") == "Not Found")
