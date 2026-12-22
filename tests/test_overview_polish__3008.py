import subprocess, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent

def test_overview_polish_frontend_behaviour():
    r = subprocess.run(["node", "--test", "tests/frontend/overview-polish-3008.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
