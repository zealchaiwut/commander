"""#3054 — Plan layout: Run overnight placement, hidden empty guide, empty draft state.
Behavioural: drives the real _smgmtRender / _smgmtFocusGuideHtml in Node with a fake DOM."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOD = ROOT / "apps/dashboard/static/src/sprint-board/board-render.js"

HARNESS = r"""
const els = {};
const mk = (id) => (els[id] ||= { id, innerHTML: '', textContent: '', style: {}, dataset: {},
  classList: { add(){}, remove(){}, toggle(){}, contains(){return false} },
  setAttribute(){}, removeAttribute(){}, addEventListener(){}, appendChild(){}, querySelector(){return null},
  querySelectorAll(){return []}, closest(){return null}, children: [], parentElement: null });
globalThis.window = globalThis; globalThis._smgmtData = null;
globalThis.document = { getElementById: (id) => mk(id), querySelector: () => null, querySelectorAll: () => [],
  createElement: () => mk('x'), addEventListener(){}, body: mk('body'), documentElement: mk('html') };
globalThis.localStorage = { getItem(){return null}, setItem(){}, removeItem(){} };
globalThis.fetch = async () => { throw new Error('live http'); };
mk('smgmt-sprint-list'); mk('smgmt-focus-guide');
const m = await import(%(mod)s);
const scenario = %(scenario)s;
const out = {};
%(body)s
console.log('RESULT' + JSON.stringify(out));
"""


def run(body, scenario=None):
    js = HARNESS % {"mod": json.dumps(MOD.as_uri()), "scenario": json.dumps(scenario or {}), "body": body}
    p = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-2000:]
    line = [l for l in p.stdout.splitlines() if l.startswith("RESULT")][0]
    return json.loads(line[6:])


EMPTY_RENDER = "m._smgmtRender({sprints:[],order:[],issues:[],sprint_plan_states:{}}); out.list = document.getElementById('smgmt-sprint-list').innerHTML; out.guide = document.getElementById('smgmt-focus-guide').innerHTML;"
DRAFT_RENDER = ("m._smgmtRender({sprints:[{label:'sprint-5'}],order:['sprint-5'],"
                "issues:[{number:1,title:'a',state:'open',labels:['sprint-5','backlog'],sprint_label:'sprint-5'},"
                "{number:2,title:'b',state:'open',labels:['sprint-5','backlog'],sprint_label:'sprint-5'}],"
                "sprint_plan_states:{'sprint-5':'draft'}}); out.list = document.getElementById('smgmt-sprint-list').innerHTML;")





def _page():
    import sys
    sys.path.insert(0, str(ROOT / "apps/dashboard"))
    import server
    from fastapi.testclient import TestClient
    c = TestClient(server.app)
    r = c.get("/project.html")
    if r.status_code != 200:
        r = c.get("/projects/x")
    assert r.status_code == 200
    return r


def test_ac1_button_style_40px_indigo_outline():
    page = (ROOT / "apps/dashboard/static/project.html")
    from fastapi.testclient import TestClient
    import sys
    sys.path.insert(0, str(ROOT / "apps/dashboard"))
    import server
    r = _page()
    css = r.text.split(".plan-run-overnight {")[1].split("}")[0]
    assert "height: 40px" in css and "#4F46E5" in css and "background: transparent" in css
    # old floating bar above the split is gone
    assert "plan-overnight-bar" not in r.text











def test_ac3_dashed_style_present():
    from fastapi.testclient import TestClient
    import sys
    sys.path.insert(0, str(ROOT / "apps/dashboard"))
    import server
    css = _page().text
    # the empty card reuses plan-new-sprint (dashed) styling
    assert "dashed" in css.split(".plan-new-sprint")[1][:400]





def test_node_behaviour_suite_plan_layout():
    """Runs tests/frontend/plan-layout-3054.test.mjs (real _smgmtRender / _smgmtFocusGuideHtml)."""
    p = subprocess.run(["node", "--test", str(ROOT / "tests/frontend/plan-layout-3054.test.mjs")],
                       capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert p.returncode == 0, p.stdout[-3000:]
