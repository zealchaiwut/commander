"""Issue #2939: mobile Create screen. Behavioural JS tests via node; page served in-process."""
import os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")


def test_frontend_behaviour_suite_passes():
    r = subprocess.run(["node", "--test", "tests/frontend/mobile-create-2939.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def _client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers import pages
    app = FastAPI()

    @app.middleware("http")
    async def rid(request, call_next):
        request.state.request_id = "t"
        return await call_next(request)
    app.include_router(pages.router)
    return TestClient(app, follow_redirects=False)


def test_bulk_create_route_serves_create_script():
    r = _client().get("/project/commander/bulk-create")
    assert r.status_code == 200
    assert "/static/mobile-create.js" in r.text
    # shared poller + token scripts are loaded on the same page (no own polling)
    assert "/static/mobile-token.js" in r.text


def test_desktop_page_still_served():
    assert _client().get("/project/commander/sprint-mgmt").status_code == 200
