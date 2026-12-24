"""Issue #2975: mobile shell ACs, exercised by running the shell module in node."""
import json, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "apps/dashboard/static/mobile-shell.js"


def _node(expr):
    code = f"const m=require({json.dumps(str(JS))});console.log(JSON.stringify({expr}));"
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_ac1_3_tab_routes_and_active_tab():
    assert _node("[m.tabHref('now','x'),m.tabHref('plan','x'),m.tabHref('create','x')]") == ["/", "/project/x/sprint-mgmt?view=plan", "/project/x/bulk-create"]
    assert _node("[m.activeTab('/project/x','?view=plan'),m.activeTab('/project/x/bulk-create',''),m.activeTab('/','')]") == ["plan", "create", "now"]


def test_ac2_4_bar_height_safe_area_and_content_padding():
    css = _node("m.CSS")
    assert "min-height:calc(56px + env(safe-area-inset-bottom" in css
    assert "padding-bottom:calc(56px + env(safe-area-inset-bottom" in css


def test_ac5_header_chips():
    st = {"usage": {"providers": {"subscription": {"pct": 41.6}}}, "ica_slots": {"provider": "ica", "in_use": [1], "cap": 3}}
    assert _node(f"[m.usageText({json.dumps(st)}),m.icaText({json.dumps(st)})]") == ["Sub 42%", "ICA 1/3"]


def test_ac6_8_10_breakpoint_exactly_767_mobile_only():
    css = _node("m.CSS")
    assert "@media (max-width:767px)" in css and "768" not in css.replace("767", "")
    assert css.startswith(".ms-bar,.ms-head,.ms-desktop{display:none}")
    assert 'nav[data-ref="shell.sidebar"]{display:none!important}' in css


def test_ac7_desktop_only_screens():
    assert _node("[m.isDesktopOnly('/project/x','?view=history'),m.isDesktopOnly('/project/x/deploy',''),m.isDesktopOnly('/project/x',''),m.isDesktopOnly('/project/x/bulk-create','')]") == [False, True, False, False]  # History is a mobile screen since #3061


def test_existing_2932_frontend_suite():
    r = subprocess.run(["node", "--test", "tests/frontend/mobile-shell-2932.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
