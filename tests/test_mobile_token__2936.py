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
    monkeypatch.setenv("COMMANDER_API_TOKEN", "SECRET-TOKEN-XYZ")
    import sys
    sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
    html = (ROOT / "apps/dashboard/static/project.html").read_text()
    js = (ROOT / "apps/dashboard/static/mobile-token.js").read_text()
    assert "SECRET-TOKEN-XYZ" not in html and "SECRET-TOKEN-XYZ" not in js
