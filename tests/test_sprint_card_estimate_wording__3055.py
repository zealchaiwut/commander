"""#3055 — sprint card estimate wording, draft age, clean-up menu. Behaviour via Node ES-module imports."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "apps" / "dashboard" / "static" / "src" / "sprint-board"


def _node(body: str) -> str:
    js = f"""
import * as R from '{SRC}/plan-readiness.js';
import * as P from '{SRC}/plan-rows.js';
import * as N from '{SRC}/plan-not-ready.js';
{body}
"""
    p = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout.strip()


def test_ac1_all_missing_says_not_estimated():
    out = _node("""console.log(R.planEstimateText({ticket_count:2,estimate_hours:0,budget_hours:3,checks:[{key:'unestimated',count:2}]}))""")
    assert out == "not estimated"


def test_ac1_some_missing_says_tilde_plus_count():
    out = _node("""console.log(R.planEstimateText({ticket_count:4,estimate_hours:1.2,budget_hours:3,checks:[{key:'unestimated',count:2}]}))""")
    assert out == "~1.2h + 2 not estimated"


def test_ac1_none_missing_keeps_budget_wording():
    out = _node("""console.log(R.planEstimateText({ticket_count:2,estimate_hours:1.5,budget_hours:3,checks:[]}))""")
    assert out == "about 1.5h of 3h estimate"
    assert "0h of" not in out


def test_ac2_draft_age_over_7_days():
    out = _node("""
const now=Date.parse('2026-12-23T00:00:00Z');
console.log(R.planDraftAgeText('2026-12-01T00:00:00Z',now)+'|'+R.planDraftAgeText('2026-12-20T00:00:00Z',now)+'|'+R.planDraftAgeText('',now));
""")
    assert out == "draft for 22 days||"


def test_ac2_draft_age_rendered_on_card_row():
    out = _node("""
R.planSetCreatedAt('sprint-29', new Date(Date.now()-22*86400000).toISOString());
R.planSetCreatedAt('sprint-30', new Date(Date.now()-2*86400000).toISOString());
console.log(R.planDraftAgeFor('sprint-29')+'|'+R.planDraftAgeFor('sprint-30'));
""")
    assert out == "draft for 22 days|"


def test_ac3_menu_items_with_tickets():
    out = _node("""
const h=P.planMenuHtml('sprint-29','Sprint 29',true,1);
const items=[...h.matchAll(/<button[^>]*data-menu-action="([^"]+)"[^>]*>([^<]*)<\\/button>/g)].map(m=>m[1]+':'+m[2]+':'+/disabled/.test(m[0]));
console.log(items.join('\\n'));
""")
    lines = out.splitlines()
    d = {l.split(":")[0]: l.split(":") for l in lines}
    assert d["edit"][1] == "Edit sprint" and d["edit"][2] == "false"
    assert d["move-to-backlog"][1] == "Move ticket to backlog" and d["move-to-backlog"][2] == "false"
    assert d["delete"][1] == "Delete empty sprint" and d["delete"][2] == "true"


def test_ac3_menu_empty_sprint_delete_enabled_move_disabled():
    out = _node("""
const h=P.planMenuHtml('sprint-29','Sprint 29',true,0);
const items=[...h.matchAll(/<button[^>]*data-menu-action="([^"]+)"[^>]*>([^<]*)<\\/button>/g)].map(m=>m[1]+':'+/disabled/.test(m[0]));
console.log(items.join(','));
""")
    d = dict(i.split(":") for i in out.split(","))
    assert d["delete"] == "false" and d["move-to-backlog"] == "true"


def test_ac3_plural_move_label_and_delete_blocked_for_non_draft():
    out = _node("""
const h=P.planMenuHtml('s','S',false,0);
console.log(/data-menu-action="delete"[^>]*disabled/.test(h)+'|'+/Move tickets to backlog/.test(P.planMenuHtml('s','S',true,3)));
""")
    assert out == "true|true"


def test_ac4_ticket_row_says_not_estimated():
    out = _node("""
const h=N.planNotReadyHtml('sprint-29',{display:'Sprint 29',pf:{dag:{tickets:[{id:'a',number:300,title:'t',size:null}]},warnings:{missing_ac:[]}},sizeMinutes:{}});
console.log(/data-chip="size">not estimated</.test(h)+'|'+/>unestimated</.test(h));
""")
    assert out == "true|false"
