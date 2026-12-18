"""#2295 — behavioral: runs the Node fetch-spy test against the real loader."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node required")
def test_failing_preflight_not_refetched_and_success_still_renders():
    r = subprocess.run(
        ["node", "--test", "tests/frontend/planning-insights-loaded-2295.test.mjs"],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
