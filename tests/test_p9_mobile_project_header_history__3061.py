"""Issue #3061 — mobile project header + History tidy-up. Behavioural (node + TestClient)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node required")
SHELL = ROOT / "apps/dashboard/static/mobile-shell.js"


def _node(js, *args):
    r = subprocess.run(["node", "-e", js, *args], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _css():
    return _node("console.log(require(process.argv[1]).CSS)", str(SHELL))


def test_ac1_mobile_header_has_project_name_switcher_issues_live_env_row():
    """Run the real build() against a tiny fake DOM and inspect the generated header."""
    js = r"""
const fs=require('fs');
let header=null;
function el(tag){const e={tag,className:'',children:[],attrs:{},style:{},classList:{add(){},contains(){return false}},
 setAttribute(k,v){this.attrs[k]=v},getAttribute(k){return this.attrs[k]||null},appendChild(c){this.children.push(c)},
 insertBefore(c){if(c&&c.tag==='header')header=c},addEventListener(){},querySelector(){return null},hidden:false,_h:''};
 Object.defineProperty(e,'innerHTML',{get(){return this._h},set(v){this._h=v}});return e;}
const doc={createElement:el,head:el('head'),body:el('body'),readyState:'complete',getElementById:()=>null,addEventListener(){}};
global.document=doc;global.window={addEventListener(){},location:{pathname:'/project/commander/history',search:''}};
global.navigator={onLine:true};
eval(fs.readFileSync(process.argv[1],'utf8'));
console.log(JSON.stringify({cls:header.className,html:header.innerHTML}));
"""
    out = json.loads(_node(js, str(SHELL)))
    header_markup = out["html"]
    assert "ms-head--proj" in out["cls"]
    assert 'class="ms-proj-name"' in header_markup and "▾" in header_markup
    assert "<select" in header_markup  # tap opens the project switcher
    assert "Issues ↗" in header_markup
    assert "ms-live-text\">Live" in header_markup
    # env chip is on its own full-width row after the title row
    assert header_markup.index("ms-envrow") > header_markup.index("ms-live")
    assert "flex-basis:100%" in _css()


def test_ac2_no_new_sprint_button_on_mobile_and_history_reachable():
    shell_css = _css()
    assert "display:none!important" in shell_css.split('[data-ref="plan.new-sprint"]')[1].split("}")[0]
    for sel in ("#smgmt-new-sprint-btn", ".plan-new-sprint"):
        assert sel in shell_css
    # History is now a mobile screen (was desktop-only)
    assert _node("const m=require(process.argv[1]);console.log(m.isDesktopOnly('/project/commander','?view=history'))",
                 str(SHELL)) == "false"


def test_ac3_search_placeholder_served_and_filters_by_number_and_ticket():
    served = TestClient(server.app).get("/project/commander/history").text
    assert 'placeholder="Search sprints (number or name)…"' in served
    assert "Search sprint or #ticket" not in served
    mod = ROOT / "apps/dashboard/static/src/sprint-board/history.js"
    src = (ROOT / "tests/fixtures/hist_search_3061.mjs").read_text()
    r = subprocess.run(["node", "--input-type=module", "-e", src.replace("process.argv[2]", json.dumps(mod.as_uri()))],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["num"] == ["sprint-1024"]
    assert out["ticket"] == ["sprint-7"]
    assert out["name"] == ["sprint-1025"]
    assert out["all"] == ["sprint-1024", "sprint-1025", "sprint-7"]


def test_ac4_status_chips_32px_single_row_scroll_sideways():
    shell_css = _css()
    chips = shell_css.split("#smgmt-subview-history .hist-status-chips{")[1].split("}")[0]
    assert "flex-wrap:nowrap" in chips and "overflow-x:auto" in chips
    chip = shell_css.split("#smgmt-subview-history .hist-status-chip{")[1].split("}")[0]
    assert "height:32px" in chip and "flex:none" in chip


def test_ac5_needs_you_card_actions_full_width_40px_and_square_menu():
    shell_css = _css()
    right = shell_css.split(".hist-row-right{")[1].split("}")[0]
    assert "flex:1 1 100%" in right
    prim = shell_css.split(".hist-row-right .hist-primary-btn{")[1].split("}")[0]
    assert "height:40px" in prim and "flex:1" in prim
    menu = shell_css.split(".hist-row-right .hist-menu-btn{")[1].split("}")[0]
    assert "width:40px" in menu and "height:40px" in menu


def test_ac6_mobile_chrome_stays_light():
    shell_css = _css()
    assert "prefers-color-scheme" not in shell_css
    assert "#18181b" in shell_css.lower() or "var(--surface" in shell_css
    assert "background:#000" not in shell_css.lower()
