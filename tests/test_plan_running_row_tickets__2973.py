"""Issue #2973: runs the Node behavioral suite (no live HTTP)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node required")
@pytest.mark.parametrize("f", ["plan-running-row-tickets-2973", "plan-expand-tickets-2930", "run-tickets-2971"])
def test_frontend_suite(f):
    r = subprocess.run(["node", "--test", f"tests/frontend/{f}.test.mjs"], cwd=ROOT,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1000:]
