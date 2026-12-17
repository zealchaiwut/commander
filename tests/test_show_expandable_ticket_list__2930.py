"""Issue #2930 — runs the behavioural Node tests for the Plan row expander."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node required")
def test_plan_expand_tickets_behaviour():
    r = subprocess.run(["node", "--test", "tests/frontend/plan-expand-tickets-2930.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
