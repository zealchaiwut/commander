"""Issue #2927 AC coverage: runs the Node behavioural test (no live HTTP)."""
import shutil, subprocess, pathlib, pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent

@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_run_view_first_paint_states():
    r = subprocess.run(["node", "--test", "tests/frontend/run-first-paint-2927.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
