"""Issue #2499 — Plan backlog panel. Behaviour is exercised by the Node test
(real module, fetch spy); this wraps it so pytest runs it. No live HTTP."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_plan_backlog_behaviour_2499():
    r = subprocess.run(
        ["node", "--test", "tests/frontend/plan-backlog-2499.test.mjs"],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
