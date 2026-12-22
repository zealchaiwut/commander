import subprocess, pathlib

def test_deploy_design_node_behaviour():
    root = pathlib.Path(__file__).resolve().parent.parent
    r = subprocess.run(["node", "--test", "tests/frontend/deploy-design-3006.test.mjs"], cwd=root, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
