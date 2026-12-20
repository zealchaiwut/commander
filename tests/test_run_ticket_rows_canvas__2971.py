"""#2971 — behavioral frontend tests run via Node's test runner (no HTTP)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node required")
def test_run_ticket_rows_acceptance_criteria():
    r = subprocess.run(
        ["node", "--test", "tests/frontend/run-tickets-2971.test.mjs", "tests/frontend/run-tickets-2501.test.mjs"],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
