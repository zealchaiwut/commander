"""Issue #2860: Dev report and Diagnostics move under Global settings."""
import os
import sys
import subprocess
import pathlib

from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
import server as srv  # noqa: E402


def _client():
    return TestClient(srv.app, follow_redirects=False)


def test_global_settings_lists_diagnostics_and_dev_report():
    c = _client()
    r = c.get("/project/commander/global-settings")
    assert r.status_code == 200
    assert 'data-ref="global-settings.diagnostics"' in r.text
    assert 'href="/settings/diagnostics"' in r.text
    assert 'data-ref="global-settings.dev-report"' in r.text
    assert 'href="/settings/dev-report"' in r.text
    for target in ("/settings/diagnostics", "/settings/dev-report"):
        assert c.get(target).status_code == 200


def test_old_urls_redirect_to_new_location():
    c = _client()
    for old, new in (("/diagnostics", "/settings/diagnostics"), ("/report", "/settings/dev-report")):
        r = c.get(old)
        assert r.status_code in (301, 302, 307, 308)
        assert r.headers["location"] == new


def test_no_top_level_nav_link_remains():
    script = (
        "const {renderSidebar}=require(process.argv[1]);"
        "const h=renderSidebar({attention_count:0,projects:[{slug:'commander',name:'commander'}]},'/');"
        "process.stdout.write(h);"
    )
    out = subprocess.run(
        ["node", "-e", script, str(ROOT / "apps/dashboard/static/shell-sidebar.js")],
        capture_output=True, text=True, check=True,
    ).stdout
    assert out
    for bad in ('href="/report"', 'href="/diagnostics"', "Dev report", "Diagnostics"):
        assert bad not in out
