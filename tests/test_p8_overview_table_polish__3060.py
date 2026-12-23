"""Issue #3060 — overview table polish. Behavioural: runs the real ES modules under node
and fetches the served overview.html via TestClient."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
OV = ROOT / "apps" / "dashboard" / "static" / "src" / "overview"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node required")


def _node(expr: str):
    script = (
        f'import * as P from "{(OV / "projects-table.js").as_uri()}";'
        f'import * as N from "{(OV / "needs-attention.js").as_uri()}";'
        f"console.log(JSON.stringify({expr}));"
    )
    r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


IDLE = {"repo": "o/r", "name": "r", "status": "idle", "counts": {"total": 0},
        "last_sprint": {"status": "complete", "label": "sprint-1", "counts": {"total": 3, "done": 3}}}


def _cell(html, ref):
    return re.search(r'overview\.projects-table\.' + ref + r'">(.*?)</td>', html, re.S).group(1)


def test_ac1_idle_progress_is_dash_only_no_bar():
    html = _node("P.rowHtml(%s)" % json.dumps(IDLE))
    cell = _cell(html, "progress")
    assert "ovt-bar" not in cell and "seg-" not in cell
    assert re.sub(r"<[^>]+>", "", cell).strip() == "—"


def test_ac1_idle_now_on_is_dash():
    html = _node("P.rowHtml(%s)" % json.dumps(IDLE))
    assert _cell(html, "now-on") == "—"


def test_ac1_running_project_still_shows_bar():
    p = {**IDLE, "status": "running", "counts": {"total": 4, "done": 1}, "now_on": {"issue": 5, "step": "coder"}}
    html = _node("P.rowHtml(%s)" % json.dumps(p))
    assert "ovt-bar" in _cell(html, "progress")
    assert "#5 coder" in _cell(html, "now-on")


def test_ac2_sprint_link_styled_blue_underline_on_hover():
    from fastapi.testclient import TestClient
    import server
    css = TestClient(server.app).get("/overview").text
    m = re.search(r"\.ovt a\s*\{([^}]*)\}", css)
    assert m and "var(--blue)" in m.group(1) and "text-decoration: none" in m.group(1)
    h = re.search(r"\.ovt a:hover\s*\{([^}]*)\}", css)
    assert h and "underline" in h.group(1)


def test_ac2_sprint_link_rendered_inside_table():
    p = {**IDLE, "status": "uat-pending", "uat_sprint": "sprint-9", "repo": "o/r"}
    html = _node("P.rowHtml(%s)" % json.dumps(p))
    assert 'data-ref="overview.projects-table.sprint-link"' in html


def test_ac3_not_ready_draft_says_draft_for_n_days():
    now = 1_800_000_000_000
    ts = "2027-01-15T08:00:00Z"
    row = {"project": "Commander", "sprint": "sprint-5", "kind": "not_ready", "type": "not_ready",
           "created_at": "2026-12-24T00:00:00Z"}
    expr = "N.metaText(%s, Date.parse('2027-01-15T00:00:00Z'))" % json.dumps(row)
    txt = _node(expr)
    assert "draft for 22 days" in txt and "ago" not in txt


def test_ac3_other_types_keep_ago():
    row = {"project": "C", "sprint": "sprint-5", "type": "failed", "created_at": "2027-01-14T23:48:00Z"}
    txt = _node("N.metaText(%s, Date.parse('2027-01-15T00:00:00Z'))" % json.dumps(row))
    assert "ago" in txt and "draft" not in txt
