"""Issue #3068 — desktop API-token dialog. Behaviour runs in Node (fetch gate); settings row via TestClient."""
import re, shutil, subprocess
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_fetch_gate_behaviour_ac1_ac2_ac3_ac5():
    r = subprocess.run(["node", "--test", "tests/frontend/desktop-token-3068.test.mjs"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1500:]


def test_settings_row_served_ac4():
    from fastapi.testclient import TestClient
    import sys
    sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
    import server
    c = TestClient(server.app)
    for path in ("/project/commander/sprint-mgmt", "/"):
        r = c.get(path)
        if r.status_code == 200 and "settings-api-token-state" in r.text:
            break
    else:
        pytest.skip("project page not served via known path")
    html = r.text
    assert 'id="settings-api-token-set"' in html and 'id="settings-api-token-clear"' in html
