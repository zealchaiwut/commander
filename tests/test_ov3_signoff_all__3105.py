"""#3105 OV3: behavioural tests run through Node (no live HTTP, fetch is faked)."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_signoff_all_behaviour_node():
    r = subprocess.run(["node", "--test", "tests/frontend/signoff-all-3105.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
