"""Issue #2982 AC coverage: mobile Create screen (reuses #2939 implementation).

Behaviour is exercised by the Node --test suite (fake DOM + fetch spy; no live
HTTP). Each AC maps to a named Node test; the test names must all pass.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE_TEST = ROOT / "tests/frontend/mobile-create-2939.test.mjs"
AC_TESTS = [
    "AC split on --- lines, empty segments ignored",
    "AC rejected_human drafts are red, show human step, have no checkbox",
    "AC drafts all checked by default; count and label live; zero disables",
    "AC submit calls /api/tickets/bulk with project + target; posts only checked via post-selected",
    "AC all unchecked disables post button",
    "AC API/auth error shown and pasted input preserved",
    "AC not mounted outside bulk-create route",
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
def test_ac_node_test_passed(node_output, name):
    assert re.search(r"✔ " + re.escape(name), node_output[1]), node_output[1]
