"""#3053 — project header: name, Resync, Bulk create. Served page parsed as DOM; Node behaviour test."""
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402


class _P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.els = []  # (tag, attrs)

    def handle_starttag(self, tag, attrs):
        self.els.append((tag, dict(attrs)))


def _page():
    c = TestClient(server.app)
    r = c.get("/project.html") if c.get("/project.html").status_code == 200 else c.get("/projects/x")
    assert r.status_code == 200
    p = _P()
    p.feed(r.text)
    return r.text, {a["id"]: (t, a) for t, a in p.els if a.get("id")}


def test_header_elements_present_and_order():
    text, ids = _page()
    for i in ("proj-header-icon", "proj-header-name", "proj-header-issues-link", "proj-live",
              "shell-resync-btn", "proj-bulk-create-btn"):
        assert i in ids, i
    pos = [text.index(f'id="{i}"') for i in ("proj-header-icon", "proj-header-name",
           "proj-header-issues-link", "proj-live", "shell-resync-btn", "proj-bulk-create-btn")]
    assert pos == sorted(pos)


def test_buttons_are_primary_and_bulk_opens_screen():
    _, ids = _page()
    for i in ("shell-resync-btn", "proj-bulk-create-btn"):
        assert "btn-primary" in ids[i][1]["class"].split()
    assert ids["proj-bulk-create-btn"][1]["onclick"].startswith("openBulkCreate")


def test_removed_controls_absent():
    _, ids = _page()
    for i in ("proj-mobile-switcher", "proj-new-ticket-btn", "proj-create-btn", "proj-create-menu",
              "smgmt-new-sprint-btn"):
        assert i not in ids, i


def test_refresh_now_reachable_from_more_menu():
    text, ids = _page()
    assert "shell-refresh-now-btn" in ids
    assert text.index('id="stab-more-trigger"') < text.index('id="shell-refresh-now-btn"') < text.index('id="stab-deploy"')


def test_empty_tab_badge_hidden_css():
    text, _ = _page()
    assert ".subtab-badge:empty { display: none; }" in text


def test_inline_resync_behaviour_node():
    js = r"""
import { runResync } from '%s/apps/dashboard/static/src/shell/resync.js';
const mk=()=>({disabled:false,textContent:'Resync from GitHub',classList:{s:new Set(),toggle(c,f){f?this.s.add(c):this.s.delete(c)},remove(c){this.s.delete(c)}},setAttribute(){},removeAttribute(){}});
const r=(s,b)=>({ok:s<300,status:s,json:async()=>b,headers:{get:()=>null}});
const out=[];
let b=mk(), timers=[], during;
await runResync({project:'o/r',button:b,inline:true,clock:()=>new Date(2026,0,1,10,42).getTime(),setTimeoutFn:(f,ms)=>timers.push([f,ms]),
 fetchFn:async()=>{during=b.textContent;return r(200,{added:1,changed:0,removed:0})},toast:()=>out.push('toast')});
console.assert(/Syncing/.test(during),'spinner');
if(b.textContent!=='Synced 10:42'||timers[0][1]!==5000||out.length) throw new Error('ok path '+b.textContent+JSON.stringify(timers.map(t=>t[1]))+out);
timers[0][0]; timers[0][0]();
if(b.textContent!=='Resync from GitHub') throw new Error('no revert');
b=mk(); timers=[];
await runResync({project:'o/r',button:b,inline:true,setTimeoutFn:(f,ms)=>timers.push([f,ms]),
 fetchFn:async()=>r(502,{detail:'boom'}),toast:()=>out.push('toast')});
if(!/boom/.test(b.textContent)||!b.classList.s.has('is-error')||out.length) throw new Error('err path '+b.textContent);
console.log('OK');
""" % ROOT
    p = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True)
    assert p.returncode == 0 and "OK" in p.stdout, p.stdout + p.stderr
