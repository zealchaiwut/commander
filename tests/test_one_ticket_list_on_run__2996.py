"""Issue #2996: runs the Node behavioural tests for the Run one-list view."""
import shutil, subprocess, pathlib, pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent

@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_run_one_list_node_behaviour():
    r = subprocess.run(["node", "--test", "tests/frontend/run-one-list-2996.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
