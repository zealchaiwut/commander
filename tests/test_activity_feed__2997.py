import shutil, subprocess, pathlib
import pytest

@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_activity_feed_ac_behaviour():
    f = pathlib.Path(__file__).parent / "frontend" / "activity-feed-2997.test.mjs"
    r = subprocess.run(["node", "--test", str(f)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
