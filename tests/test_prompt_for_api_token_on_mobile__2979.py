"""#2979 — runs the Node behavioural tests for the mobile token prompt."""
import shutil, subprocess, pathlib, pytest
ROOT = pathlib.Path(__file__).resolve().parents[1]

@pytest.mark.skipif(not shutil.which("node"), reason="node required")
@pytest.mark.parametrize("f", ["mobile-token-2979.test.mjs", "mobile-token-2936.test.mjs"])
def test_mobile_token_frontend(f):
    r = subprocess.run(["node", "--test", str(ROOT / "tests/frontend" / f)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-3000:]
