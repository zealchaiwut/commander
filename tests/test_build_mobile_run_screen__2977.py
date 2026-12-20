"""Issue #2977: mobile Run screen. Executes mobile-run.js in node against a fake DOM (no network)."""
import json, re, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "apps/dashboard/static/mobile-run.js"

HARNESS = r"""
const api=require(process.argv[1]);
const out={};
const run=(o={})=>Object.assign({run_id:'r1',sprint_label:'sprint-9',status:'running',current_issue:12,current_step:'coder',
 ticket_titles:{11:'A',12:'B',13:'C',14:'D',15:'E',16:'F'},
 ticket_statuses:[13,11,12,14,15,16].map((n,i)=>({issue:n,status:n==11?'failed':n==12?'running':'queued'})),
 outcomes:[{issue:11,ok:false,step:'tester',detail:'boom'}]},o);
function el(){const e={_h:'',hidden:false,textContent:'',children:[],q:{},listeners:{},classList:{add(){},remove(){}},
 set innerHTML(v){this._h=v},get innerHTML(){return this._h},setAttribute(){},appendChild(c){this.children.push(c)},
 addEventListener(t,f){this.listeners[t]=f},querySelector(s){return this.q[s]||(this.q[s]=el())},parentNode:null};return e;}
const flush=()=>new Promise(r=>setTimeout(r,5));
const tgt=a=>({closest:()=>({getAttribute:k=>a[k],disabled:false})});
async function mount(runObj){
 const doc={head:el(),body:el(),hidden:false,createElement:el,listeners:{},dispatchEvent(){},
  addEventListener(t,f){this.listeners[t]=f},removeEventListener(t,f){if(this.listeners[t]===f)delete this.listeners[t]}};
 const fetches=[];let sub,unsub=0;const timers={};let tid=0;const cleared=[];
 const win={location:{pathname:'/project/alpha',search:'?view=run'},CustomEvent:class{constructor(t,o){this.type=t;this.detail=o.detail}},
  setInterval:(f,ms)=>{timers[++tid]=ms;return tid},clearInterval:i=>{cleared.push(i);delete timers[i]},
  addEventListener(){},removeEventListener(){},
  fetch:(u,o)=>{fetches.push([u,o&&o.method]);return Promise.resolve({ok:true,text:()=>Promise.resolve('')})},
  commanderStatus:{subscribe:f=>{sub=f},unsubscribe:f=>{unsub++},start(){},
   limitedFetch:u=>{fetches.push([u,'LIM']);return Promise.resolve({ok:true,text:()=>Promise.resolve('1\n2\n3\n4\n5\n6')})},
   dispatchRunCached:()=>Promise.resolve(runObj)}};
 const host=api.mount(doc,win);
 await sub({projects:[{project:'o/alpha',running:{run_id:'r1'}}]});await flush();
 return {host,doc,win,fetches,timers,cleared,unsubs:()=>unsub};
}
(async()=>{
 const which=process.argv[2];
 if(which==='stop'){
  const m=await mount(run());const click=m.host.listeners.click;
  const conf=m.host.querySelector('.mr-h').querySelector('.mr-confirm');
  const posts=()=>m.fetches.filter(f=>f[1]==='POST').length;
  click({target:tgt({'data-action':'stop'}),preventDefault(){}});
  out.afterTap={hidden:conf.hidden,posts:posts()};
  click({target:tgt({'data-action':'stop-cancel'}),preventDefault(){}});
  out.afterCancel={hidden:conf.hidden,posts:posts()};
  click({target:tgt({'data-action':'stop'}),preventDefault(){}});
  click({target:tgt({'data-action':'stop-confirm'}),preventDefault(){}});await flush();
  out.posts=m.fetches.filter(f=>f[1]==='POST');
 }
 if(which==='tail'){
  const m=await mount(run());
  out.lim=m.fetches.filter(f=>f[1]==='LIM').map(f=>f[0]);
  out.html=m.host.querySelector('.mr-n').innerHTML;
  out.timers=Object.values(m.timers);
  out.few=api.nowHtml(run(),['x','y']);out.none=api.nowHtml(run(),[]);
 }
 if(which==='unmount'){
  const m=await mount(run());
  out.before=Object.keys(m.timers).length;
  m.doc.hidden=true;m.doc.listeners.visibilitychange();
  out.afterHidden=Object.keys(m.timers).length;
  m.doc.hidden=false;m.doc.listeners.visibilitychange();
  out.afterShown=Object.keys(m.timers).length;
  m.host.unmount();
  out.afterUnmount=Object.keys(m.timers).length;
  out.unsubs=m.unsubs();out.visListener=!!m.doc.listeners.visibilitychange;
  m.host.unmount();
 }
 if(which==='failed'){
  const m=await mount(run());const opened=[];m.win.commanderRetrySheet={open:c=>opened.push(c)};
  m.host.listeners.click({target:tgt({'data-ref':'m.run-failed-row','data-issue':'11'}),preventDefault(){}});
  out.opened=opened;
  out.tickets=api.ticketsHtml(run());
 }
 if(which==='render'){
  out.header=api.headerHtml(run(),'alpha',false);out.tickets=api.ticketsHtml(run());out.css=api.CSS;
 }
 console.log(JSON.stringify(out));
})();
"""

def node(which):
    r = subprocess.run(["node", "-e", HARNESS, str(JS), which], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_ac_mobile_only_layout_desktop_unchanged():
    css = node("render")["css"]
    assert css.startswith(".mr-root{display:none}@media (max-width:767px){")
    assert css.count("@media") == 1


def test_ac_header_and_controls_render():
    h = node("render")["header"]
    assert 'data-ref="m.run-header"' in h and 'data-ref="m.run-controls"' in h
    assert "Sprint 9" in h and "Running" in h and 'data-action="stop"' in h


def test_ac_stop_confirm_and_cancel():
    o = node("stop")
    assert o["afterTap"] == {"hidden": False, "posts": 0}
    assert o["afterCancel"] == {"hidden": True, "posts": 0}
    assert o["posts"] == [["/api/sprints/dispatch/r1/stop", "POST"]]


def test_ac_log_tail_last_four_and_3s_refresh():
    o = node("tail")
    assert any("tail=4" in u for u in o["lim"])
    assert "3\n4\n5\n6" in o["html"] and "\n2\n" not in o["html"]
    assert o["timers"] == [3000]
    assert "x\ny" in o["few"]
    assert "No log output yet" in o["none"]


def test_ac_polling_stops_on_hidden_and_unmount():
    o = node("unmount")
    assert o["before"] == 1 and o["afterHidden"] == 0 and o["afterShown"] == 1
    assert o["afterUnmount"] == 0 and o["unsubs"] == 1 and o["visListener"] is False


def test_ac_all_tickets_listed():
    h = node("render")["tickets"]
    for n in (13, 11, 12, 14, 15, 16):
        assert f"#{n}" in h


def test_ac_failed_row_opens_retry_sheet():
    o = node("failed")
    assert len(o["opened"]) == 1 and o["opened"][0]["issue"] == 11
    assert o["tickets"].count('data-ref="m.run-failed-row"') == 1


def test_ac_tap_targets_44px_no_overflow():
    css = node("render")["css"]
    assert "min-height:44px" in re.search(r"\.mr-btn\{[^}]*\}", css).group(0)
    assert "min-height:44px" in re.search(r"\.mr-trow\{[^}]*\}", css).group(0)
    assert "overflow-wrap:anywhere" in css
