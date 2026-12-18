import shutil, subprocess, pathlib, pytest

@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_overview_header_and_environments_frontend_ac__2861():
    root = pathlib.Path(__file__).resolve().parent.parent
    r = subprocess.run(["node", "--test", "tests/frontend/overview-header-envs-2861.test.mjs"],
                       cwd=root, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
