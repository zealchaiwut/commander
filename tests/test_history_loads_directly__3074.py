"""#3074 History loads when opened directly. Behavioural: JS via node, CSS via served page."""
import re, shutil, subprocess
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "apps/dashboard/static/project.html"


@pytest.mark.skipif(shutil.which("node") is None, reason="node required")
def test_ac1_ac3_history_js_behaviour():
    r = subprocess.run(["node", "--test", "tests/frontend/history-direct-3074.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


def test_ac4_padding_and_search_width_served():
    # Rule values parsed from the served stylesheet (no browser engine available).
    css = HTML.read_text()
    pad = re.search(r"#smgmt-subview-history\.show\s*\{([^}]*)\}", css)
    assert pad and re.search(r"padding:\s*20px", pad.group(1))
    srch = re.search(r"\.hist-search\s*\{([^}]*)\}", css)
    w = int(re.search(r"width:\s*(\d+)px", srch.group(1)).group(1))
    assert w >= 240 and "max-width:100%" in srch.group(1).replace(" ", "")
