"""Issue #2943: mobile Plan write actions. Node behavioural suite + server paths via TestClient."""
import shutil, subprocess, sys
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def client():
    sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
    from server import app
    return TestClient(app)


@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_mobile_plan_write_actions_behaviour_suite_passes():
    r = subprocess.run(["node", "--test", "tests/frontend/mobile-plan-2943.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1000:]


def test_complete_after_dispatch_409_when_no_sprint_pr(client):
    """Server half of the fallback AC: no recorded PR -> 409 (client then uses finish-bg)."""
    from routers import sprints
    with patch("project_resolver.resolve_project_path", return_value=str(ROOT)), \
         patch("services.sprint_manager.complete_after_dispatch.complete_after_dispatch", return_value={"ok": False}):
        r = client.post("/api/sprints/sprint-9/complete-after-dispatch", json={"project": "o/r", "preview": True})
    assert r.status_code == 409
    assert "sprint" in r.json()["detail"].lower()


def test_preflight_fix_rejects_bad_label(client):
    r = client.post("/api/sprints/bad%20label!/preflight-fix?project=o/r")
    assert r.status_code in (400, 404, 422)
