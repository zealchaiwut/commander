"""#2221: unused FBOX_DISPLAY_NONE_PAT removed; remaining css-dedup tests still pass."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "tests" / "frontend" / "css-dedup-fbox-2158.test.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="node required")
def test_css_dedup_node_suite_still_passes():
    r = subprocess.run(["node", "--test", str(TARGET)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "fail 0" in r.stdout


def test_unused_constant_no_longer_declared():
    # AC is the absence of a declaration; absence cannot be observed behaviorally.
    assert "FBOX_DISPLAY_NONE_PAT" not in TARGET.read_text()
