"""Issue #2936 AC tests: mobile API token prompt. Behaviour via node --test; served HTML via TestClient."""
import shutil, subprocess
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_token_flows_node():
    r = subprocess.run(["node", "--test", "tests/frontend/mobile-token-2936.test.mjs"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_existing_mobile_frontend_tests_still_pass():
    r = subprocess.run(["node", "--test", "tests/frontend/mobile-run-2934.test.mjs", "tests/frontend/mobile-retry-sheet-2935.test.mjs"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


def test_served_html_loads_script_without_token(monkeypatch):
    """The served page and script load the token prompt and never embed the server token."""
    monkeypatch.setenv("COMMANDER_API_TOKEN", "SECRET-TOKEN-XYZ")
    import sys
    sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
    from starlette.testclient import TestClient
    from server import app

    client = TestClient(app, raise_server_exceptions=False)
    page = client.get("/static/project.html")
    script = client.get("/static/mobile-token.js")
    assert page.status_code == 200 and script.status_code == 200
    assert '<script src="/static/mobile-token.js"' in page.text
    assert "SECRET-TOKEN-XYZ" not in page.text and "SECRET-TOKEN-XYZ" not in script.text
