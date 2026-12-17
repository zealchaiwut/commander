"""Issue #2932: mobile shell. Behavioural JS tests run via node; pages served in-process."""
import os, subprocess, sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")


def test_frontend_behaviour_suite_passes():
    r = subprocess.run(["node", "--test", "tests/frontend/mobile-shell-2932.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("path", ["/", "/project/commander/sprint-mgmt"])
def test_pages_serve_shell_script_and_viewport_fit(path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers import pages
    app = FastAPI()
    @app.middleware("http")
    async def rid(request, call_next):
        request.state.request_id = "t"
        return await call_next(request)
    app.include_router(pages.router)
    r = TestClient(app).get(path)
    assert r.status_code == 200
    assert "/static/mobile-shell.js" in r.text
    assert "viewport-fit=cover" in r.text
