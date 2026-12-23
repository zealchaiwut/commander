"""Issue #2846 — diagnostics honesty, theme honoured, Dev report Generate now, XL guard."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
for p in (str(ROOT), str(ROOT / "apps" / "dashboard")):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient  # noqa: E402

import server as srv  # noqa: E402

STATIC = ROOT / "apps" / "dashboard" / "static"
ORDER = ["dashboard", "database", "github", "claude", "disk", "stuck_sprints"]


def _node(expr):
    code = f"const m=require({json.dumps(str(STATIC))}+'/'+process.argv[1]);console.log(JSON.stringify({expr}))"
    r = subprocess.run(["node", "-e", code, *sys.argv[:0], "x"], capture_output=True, text=True)
    return r


def _run(module, expr):
    code = f"const m=require('{STATIC}/{module}');console.log(JSON.stringify({expr}))"
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_ux_b6_diagnostics__banner_not_operational_when_all_unknown():
    checks = {n: {"status": "unknown"} for n in ORDER}
    out = _run("diagnostics-banner.js", f"m.deriveBanner({json.dumps(checks)}, {json.dumps(ORDER)})")
    assert out["status"] != "ok"
    assert "All systems operational" not in out["text"]
    assert "Run checks" in out["text"]


def test_ux_b6_diagnostics__banner_degraded_with_one_failing_check():
    checks = {n: {"status": "ok"} for n in ORDER}
    checks["database"] = {"status": "warn"}
    out = _run("diagnostics-banner.js", f"m.deriveBanner({json.dumps(checks)}, {json.dumps(ORDER)})")
    assert out["status"] == "degraded"
    assert out["text"].startswith("Degraded")
    allok = {n: {"status": "ok"} for n in ORDER}
    assert _run("diagnostics-banner.js", f"m.deriveBanner({json.dumps(allok)}, {json.dumps(ORDER)})")["text"] == "All systems operational"


def test_ux_b6_diagnostics__light_theme_applied_on_diagnostics_and_report():
    # #3059: one light theme everywhere; stored value and OS preference are ignored
    assert _run("theme-init.js", "m.resolveTheme({getItem:k=>k==='theme'?'dark':null,length:0,key:()=>null},true)") == "light"
    assert _run("theme-init.js", "m.resolveTheme({getItem:k=>k==='theme'?'light':null,length:0,key:()=>null},true)") == "light"
    # per-project settings key also honoured
    assert _run("theme-init.js", "m.resolveTheme({getItem:k=>k==='settings:commander:theme'?'light':null,length:1,key:()=>'settings:commander:theme'},true)") == "light"
    assert _run("theme-init.js", "m.resolveTheme({getItem:()=>null,length:0,key:()=>null},false)") == "light"
    c = TestClient(srv.app)
    for path in ("/diagnostics", "/report"):
        r = c.get(path)
        assert r.status_code == 200, path
        assert "/static/theme-init.js" in r.text, path
    assert c.get("/static/theme-init.js").status_code == 200


def test_ux_b6_diagnostics__empty_report_has_generate_now_control():
    c = TestClient(srv.app)
    html = c.get("/report").text
    assert 'id="generate-now"' in html and "Generate now" in html
    # the generator endpoint it calls exists and is routed
    r = c.get("/api/dev-report", params={"force": 1, "date": "2000-01-01"})
    assert r.status_code != 405


def test_ux_b6_diagnostics__xl_suggestion_never_lower_than_l():
    by = {"L": {"count": 5, "avg_minutes": 17}, "XL": {"count": 2, "avg_minutes": 11}}
    out = _run("diagnostics-banner.js", f"m.sizeSuggestion({json.dumps(by)},'XL')")
    assert out["insufficient"] is True
    ok = {"L": {"count": 5, "avg_minutes": 17}, "XL": {"count": 2, "avg_minutes": 30}}
    out = _run("diagnostics-banner.js", f"m.sizeSuggestion({json.dumps(ok)},'XL')")
    assert out == {"insufficient": False, "avg": 30}
