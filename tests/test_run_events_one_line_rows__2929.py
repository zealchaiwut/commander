"""Issue #2929: run it via the Node behavioural suite (jsdom-free, fetch-spied)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node required")
def test_run_event_rows_behaviour_suite():
    r = subprocess.run(
        ["node", "--test", "tests/frontend/run-events-rows-2929.test.mjs",
         "tests/frontend/run-log-events-2502.test.mjs"],
        cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1000:]
