"""Runs the node behavioural tests for issue #2854 (no live HTTP)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node required")
def test_shell_never_blanks__frontend_acs():
    r = subprocess.run(
        ["node", "--test", "tests/frontend/shell-never-blanks-2854.test.mjs"],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
