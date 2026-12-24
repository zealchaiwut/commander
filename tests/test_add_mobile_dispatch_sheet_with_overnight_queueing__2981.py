"""Issue #2981 AC coverage: mobile Dispatch sheet. Behaviour runs in Node (fake DOM + fetch spy; no live HTTP)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE_TEST = ROOT / "tests/frontend/mobile-dispatch-2981.test.mjs"
AC_TESTS = [
    "AC default mode Overnight, merge and sign-off are separate choices in markup (#3087)",
    "AC toggle and mode go into the dispatch payload",
    "AC idle dispatch starts run, closes sheet",
    "AC running project queues: 'Queued after Sprint N'",
    "AC 409 never shown raw",
    "AC dismiss closes without dispatching",
    "AC not opened on desktop widths",
    "AC ICA slots + usage line",
]


@pytest.fixture(scope="module")
def node_output():
    if not shutil.which("node"):
        pytest.skip("node not installed")
    r = subprocess.run(["node", "--test", str(NODE_TEST)], cwd=ROOT, capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout


def test_node_suite_passes(node_output):
    assert node_output[0] == 0, node_output[1]


@pytest.mark.parametrize("name", AC_TESTS)
def test_ac_node_test_passed(node_output, name):
    assert re.search(r"✔ " + re.escape(name), node_output[1]), node_output[1]
