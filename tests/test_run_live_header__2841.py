"""Issue #2841: runs the behavioral node tests for the Run tab live header."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_run_live_header_node_behavior():
    r = subprocess.run(["node", "--test", "tests/frontend/run-live-header-2841.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
