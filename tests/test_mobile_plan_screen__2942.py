"""Issue #2942: mobile Plan screen is served and wired into the project page."""
import subprocess, shutil, sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def client():
    sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
    from server import app
    return TestClient(app)


def test_mobile_plan_asset_served_and_page_loads_it(client):
    js = client.get("/static/mobile-plan.js")
    assert js.status_code == 200
    page = client.get("/project/commander")
    assert page.status_code == 200
    assert "/static/mobile-plan.js" in page.text  # served route includes the script tag


@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_mobile_plan_behaviour_suite_passes():
    r = subprocess.run(["node", "--test", "tests/frontend/mobile-plan-2942.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1000:]
