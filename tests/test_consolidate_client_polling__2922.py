"""Issue #2922: runs the Node behavioural tests for the shared status poller."""
import shutil, subprocess
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent

@pytest.mark.skipif(shutil.which("node") is None, reason="node required")
def test_shared_poller_request_count_inflight_visibility():
    r = subprocess.run(["node", "--test", "tests/frontend/status-poller-2922.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
