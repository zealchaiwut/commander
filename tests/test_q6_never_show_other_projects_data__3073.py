"""#3073 — never show another project's data while loading.

Behaviour: node --test (fetch spies / slow responses) + headless Chromium
computed state with scripts stripped (no live HTTP).
"""
import re
import subprocess
from pathlib import Path

import json
import tempfile
import pytest

HTML = Path(__file__).resolve().parent.parent / "apps/dashboard/static/project.html"
CHROME = next(iter(sorted(Path.home().glob(
    "Library/Caches/ms-playwright/chromium-*/chrome-mac*/*.app/Contents/MacOS/Google Chrome for Testing"))[::-1]), None)


def _run(width, body_js):
    html = re.sub(r"<script\b[^>]*>.*?</script>", "", HTML.read_text(), flags=re.S | re.I)
    probe = ("<script>window.addEventListener('load',function(){var o={};" + body_js +
             "var p=document.createElement('pre');p.id='probe-out';p.textContent=JSON.stringify(o);"
             "document.body.appendChild(p);});</script>")
    html = html.replace("</body>", probe + "</body>")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "p.html"
        f.write_text(html)
        r = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--no-sandbox",
                            f"--window-size={width},900", "--virtual-time-budget=3000",
                            "--dump-dom", f"file://{f}"], capture_output=True, text=True, timeout=90)
    m = re.search(r'<pre id="probe-out">(.*?)</pre>', r.stdout, re.S)
    assert m, r.stderr[-500:]
    return json.loads(m.group(1).replace("&quot;", '"'))

ROOT = Path(__file__).resolve().parent.parent


def test_node_behaviour_cache_resync_and_late_response_dropped():
    r = subprocess.run(["node", "--test", "tests/frontend/q6-project-switch-3073.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-500:]


@pytest.mark.skipif(CHROME is None, reason="chromium required")
def test_write_buttons_disabled_and_baseline_empty_before_project_known():
    js = ("var r=document.getElementById('shell-resync-btn'),b=document.getElementById('proj-bulk-create-btn'),"
          "l=document.getElementById('baseline-status-line');"
          "o.r=r.disabled;o.b=b.disabled;o.rv=getComputedStyle(r).display;o.line=l?l.textContent.trim():'';")
    o = _run(1280, js)
    assert o["r"] is True and o["b"] is True
    assert o["rv"] != "none"
    assert "failed" not in o["line"] and "passed" not in o["line"]
