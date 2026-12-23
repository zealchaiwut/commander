"""Issue #2972: run its Node behavioral tests (rendering is frontend JS)."""
import shutil, subprocess, pathlib
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent

@pytest.mark.skipif(shutil.which("node") is None, reason="node required")
def test_run_events_rows_frontend_behavior():
    r = subprocess.run(["node", "--test", "tests/frontend/run-events-2972.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
