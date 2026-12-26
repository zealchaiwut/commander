"""#3072 — project header: behaviour via headless Chromium computed styles.

Scripts are stripped from the page (no live HTTP); a probe script reports computed styles.
"""
import json
import re
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "apps/dashboard/static/project.html"
CHROME = next(iter(sorted(Path.home().glob(
    "Library/Caches/ms-playwright/chromium-*/chrome-mac*/*.app/Contents/MacOS/Google Chrome for Testing"))[::-1]), None)

pytestmark = pytest.mark.skipif(CHROME is None, reason="chromium required")

PROBE = """<script>
window.addEventListener('load',function(){
 var o={};var cs=function(s){var e=document.querySelector(s);return e?getComputedStyle(e).display:'MISSING'};
 %s
 var p=document.createElement('pre');p.id='probe-out';p.textContent=JSON.stringify(o);document.body.appendChild(p);});
</script>"""


def _run(width, body_js):
    html = HTML.read_text()
    html = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S | re.I)
    html = html.replace("</body>", (PROBE % body_js) + "</body>")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "p.html"
        f.write_text(html)
        r = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--no-sandbox",
                            f"--window-size={width},900", "--virtual-time-budget=3000",
                            "--dump-dom", f"file://{f}"], capture_output=True, text=True, timeout=90)
    m = re.search(r'<pre id="probe-out">(.*?)</pre>', r.stdout, re.S)
    assert m, r.stderr[-500:]
    return json.loads(m.group(1).replace("&quot;", '"'))


def test_ac1_project_name_visible_on_desktop():
    o = _run(1280, "o.name=cs('#proj-header-name');o.w=document.querySelector('#proj-header-name').getBoundingClientRect().width;")
    assert o["name"] != "none" and o["w"] > 0


def test_ac2_desktop_env_chip_removed_even_when_populated():
    js = ("var c=document.getElementById('env-chip');c.hidden=false;c.textContent='UAT';o.chip=cs('#env-chip');")
    assert _run(1280, js)["chip"] == "none"


def test_ac2_mobile_keeps_env_chip():
    js = ("var c=document.getElementById('env-chip');c.hidden=false;c.textContent='UAT';o.chip=cs('#env-chip');")
    assert _run(400, js)["chip"] != "none"


def test_ac3_grey_pill_disappears_when_hidden():
    js = ("var s=document.getElementById('proj-live-skel');o.before=cs('#proj-live-skel');"
          "s.hidden=true;o.after=cs('#proj-live-skel');")
    o = _run(1280, js)
    assert o["before"] != "none" and o["after"] == "none"


def test_ac3_global_hidden_beats_author_display():
    js = ("var e=document.createElement('div');e.className='proj-live';e.style.display='';"
          "var s=document.createElement('span');s.className='proj-skel';s.hidden=true;document.body.appendChild(s);"
          "o.skel=getComputedStyle(s).display;")
    assert _run(1280, js)["skel"] == "none"
