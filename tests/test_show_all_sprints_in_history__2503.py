"""#2503: runs the behavioural Node test (no live HTTP; fetch is stubbed)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node required")
def test_history_status_filters_behaviour_2503():
    r = subprocess.run(
        ["node", "--test", "tests/frontend/history-status-filters-2503.test.mjs"],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
