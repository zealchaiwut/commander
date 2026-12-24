"""Issue #2976: mobile Now screen — cached-first render, no-flash refresh, error indicator.
Runs mobile-now.js in node against a minimal fake DOM (no network)."""
import json, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "apps/dashboard/static/mobile-now.js"

HARNESS = r"""
const fs=require('fs');
const src=fs.readFileSync(process.argv[1],'utf8');
function el(tag){const e={tag,children:[],attrs:{},style:{},hidden:false,_h:'',writes:0,listeners:{},
  set innerHTML(v){this._h=v;this.writes++;this._secs=null;},get innerHTML(){return this._h;},
  setAttribute(k,v){this.attrs[k]=v;},appendChild(c){this.children.push(c);return c;},insertBefore(c){this.children.unshift(c);return c;},
  addEventListener(t,f){this.listeners[t]=f;},
  querySelector(sel){const k=/"([^"]+)"/.exec(sel)[1];this._secs=this._secs||{};return this._secs[k]=this._secs[k]||el('section');},
  parentNode:{insertBefore(n){global.__host=n;}}};return e;}
const store={'commander.mobile.now':JSON.stringify(JSON.parse(process.argv[2]))};
global.localStorage={getItem:k=>store[k]||null,setItem:(k,v)=>{store[k]=v;}};
const errCbs=[],subs=[];
global.window={commanderStatus:{subscribe:f=>subs.push(f),onError:f=>errCbs.push(f),start(){}}};
global.fetch=()=>Promise.resolve({ok:true,json:()=>Promise.resolve({rows:[]})});
global.document={readyState:'complete',head:el('head'),querySelector:s=>el('anchor'),createElement:el};
const created=[];const orig=document.createElement;document.createElement=t=>{const e=orig(t);created.push(e);return e;};
eval(src);
const host=global.__host;
const out={};
out.cachedRunning=host.querySelector('[data-ref="m.running"]').innerHTML;
out.cachedIdle=host.querySelector('[data-ref="m.idle-projects"]').innerHTML;
const stale=created.find(e=>e.attrs['data-ref']==='m.now.error');
out.staleHiddenInitially=stale.hidden;
const w0=host.querySelector('[data-ref="m.running"]').writes;
errCbs.forEach(f=>f());
out.staleAfterError=stale.hidden;
out.cachedStillThere=host.querySelector('[data-ref="m.running"]').innerHTML===out.cachedRunning;
const st=JSON.parse(process.argv[2]).status;
subs.forEach(f=>f(st));
const w1=host.querySelector('[data-ref="m.running"]').writes;
out.staleAfterFresh=stale.hidden;
out.writesOnIdentical=w1-w0;
subs.forEach(f=>f({projects:[{project:'o/beta',running:null}]}));
out.runningAfterChange=host.querySelector('[data-ref="m.running"]').innerHTML;
console.log(JSON.stringify(out));
"""

STATUS = {"projects": [
    {"project": "o/alpha-app", "running": {"label": "sprint-7", "done": 2, "failed": 0, "running": 1, "queued": 2, "total": 5}},
    {"project": "o/beta", "running": None}]}


def _run():
    r = subprocess.run(["node", "-e", HARNESS, str(JS), json.dumps({"status": STATUS, "attention": {"rows": []}})],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_cached_first_paint_has_running_and_idle():
    o = _run()
    assert "Alpha App" in o["cachedRunning"] and "2/5" in o["cachedRunning"]
    assert "Beta" in o["cachedIdle"]


def test_error_indicator_nonblocking_and_cache_kept():
    o = _run()
    assert o["staleHiddenInitially"] is True
    assert o["staleAfterError"] is False
    assert o["cachedStillThere"] is True


def test_fresh_response_no_dom_rewrite_and_clears_error():
    o = _run()
    assert o["writesOnIdentical"] == 0  # identical data: no flash
    assert o["staleAfterFresh"] is True


def test_changed_data_updates_view_with_empty_state():
    o = _run()
    assert "Nothing running" in o["runningAfterChange"]


def test_existing_mobile_now_frontend_suite():
    r = subprocess.run(["node", "--test", "tests/frontend/mobile-now-2933.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
