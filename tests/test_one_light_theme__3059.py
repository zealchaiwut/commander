"""Issue #3059 — one light theme everywhere. Behavioural: served pages, resolver, lint script."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402

DARK = re.compile(r"prefers-color-scheme\s*:\s*dark")
PAGES = ["/", "/autopilot", "/overview", "/project/commander", "/project/commander/plan",
         "/project/commander/run", "/project/commander/history", "/design", "/settings/dev-report"]
STYLES = ["/static/css/tokens.css", "/static/theme-init.js"]


def test_ac1_no_dark_media_in_served_pages_and_color_scheme_light_on_root():
    c = TestClient(server.app)
    seen = 0
    for p in PAGES + STYLES:
        r = c.get(p)
        if r.status_code != 200:
            continue
        seen += 1
        assert not DARK.search(r.text), f"{p} has prefers-color-scheme: dark"
    assert seen >= 5
    tokens = c.get("/static/css/tokens.css").text
    root = re.search(r":root\s*\{([^}]*)\}", tokens).group(1)
    assert re.search(r"color-scheme\s*:\s*light", root)


@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_ac2_resolver_returns_light_in_os_dark_and_with_stored_dark():
    js = ("const {resolveTheme}=require(process.argv[1]);"
          "const s={getItem:k=>'dark',length:0,key:()=>null};"
          "console.log(resolveTheme(s,true), resolveTheme(s,false));")
    r = subprocess.run(["node", "-e", js, str(ROOT / "apps/dashboard/static/theme-init.js")],
                       capture_output=True, text=True, timeout=60)
    assert r.stdout.split() == ["light", "light"], r.stdout + r.stderr


def test_ac2_served_project_bootstrap_ignores_stored_dark_theme():
    text = TestClient(server.app).get("/project/commander/plan").text
    boot = re.search(r"<script>\s*\(function\(\) \{.*?\}\)\(\);\s*</script>", text, re.S).group(0)
    assert "var theme = 'light'" in boot
    assert "theme = v" not in boot and "'dark'" not in boot


def test_ac3_lint_fails_when_dark_block_added_and_passes_on_repo(tmp_path):
    script = ROOT / "scripts" / "check_no_dark_theme.py"
    ok = subprocess.run([sys.executable, str(script)], cwd=ROOT, capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout
    (tmp_path / "x.css").write_text("@media (prefers-color-scheme: dark) { body { color: #fff } }")
    bad = subprocess.run([sys.executable, str(script), "--root", str(tmp_path)],
                         capture_output=True, text=True)
    assert bad.returncode == 1 and "x.css" in bad.stdout
