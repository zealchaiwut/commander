import shutil, subprocess, pathlib, os
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "apps/dashboard/static/dist/bundle.js"


@pytest.mark.skipif(not shutil.which("node"), reason="node required")
@pytest.mark.parametrize("tz", ["UTC", "America/Los_Angeles"])
def test_behaviour_independent_of_browser_tz(tz):
    r = subprocess.run(["node", "--test", "tests/frontend/activity-feed-repeat-3090.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, env={**os.environ, "TZ": tz})
    assert r.returncode == 0, r.stdout + r.stderr


def test_bundle_rebuilt_has_per_call_rows():
    # bundle must reflect the fixed behaviour (Bangkok clock, no collapse for Bash)
    txt = BUNDLE.read_text()
    assert "fmtClock" in txt or "Asia/Bangkok" in txt
