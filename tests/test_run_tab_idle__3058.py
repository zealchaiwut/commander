"""Issue #3058 — idle Run tab. Behavioral Node tests + CSS spacing invariants."""
import re, shutil, subprocess
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "apps/dashboard/static/project.html"


@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_ac1_ac2_idle_card_and_skeleton_behavior():
    r = subprocess.run(["node", "--test", "tests/frontend/run-idle-3058.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


def test_ac3_spacing_css_20_padding_16_gap_baseline_inside():
    # Computed styles need a browser engine; check the declared rules.
    css = HTML.read_text()
    m = re.search(r"#smgmt-subview-running\.show\s*\{([^}]*)\}", css)
    assert m, "run view layout rule missing"
    body = m.group(1)
    assert "padding: 20px" in body and "gap: 16px" in body
    line = re.search(r'<div id="baseline-status-line"[^>]*>', css).group(0)
    assert "padding" not in line
    assert 'id="smgmt-running-empty"' not in css
