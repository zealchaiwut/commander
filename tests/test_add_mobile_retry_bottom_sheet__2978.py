"""Issue #2978 AC coverage: mobile Retry bottom sheet.

The sheet is vanilla JS, so behaviour is exercised by the Node --test suite
(fake DOM + fetch spy; no live HTTP). Each AC maps to a named Node test.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE_TEST = ROOT / "tests/frontend/mobile-retry-sheet-2935.test.mjs"
AC_TESTS = [
    "AC label: Retry in Sprint N.k computed from sprint label",
    "AC default mode tester selected, one radio group",
    "AC dialog a11y, why block, edit spec link",
    "AC retry payload: mode + note, empty note omitted",
    "AC focus trap wraps in both directions",
    "AC open: focus inside, scroll locked; Esc closes and restores focus",
    "AC close button and scrim close",
    "AC submit sends one request with mode+note, closes, refreshes via shared poller",
    "AC failure keeps sheet open with inline error, mode and note kept",
    "AC move to backlog uses existing sprint-label endpoint then closes",
    "AC desktop: sheet not rendered",
]


@pytest.fixture(scope="module")
def node_output():
    if not shutil.which("node"):
        pytest.skip("node not installed")
    r = subprocess.run(["node", "--test", str(NODE_TEST)], cwd=ROOT,
                       capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout


def test_node_suite_passes(node_output):
    assert node_output[0] == 0, node_output[1]


@pytest.mark.parametrize("name", AC_TESTS)
def test_ac_passes(node_output, name):
    assert "✔ " + name in node_output[1]
