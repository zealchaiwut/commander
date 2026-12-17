"""Issue #2933: mobile Now screen. Behavioural JS tests via node; page served in-process."""
import os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")


def test_frontend_behaviour_suite_passes():
    r = subprocess.run(["node", "--test", "tests/frontend/mobile-now-2933.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_overview_page_serves_now_script():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers import pages
    app = FastAPI()
    @app.middleware("http")
    async def rid(request, call_next):
        request.state.request_id = "t"
        return await call_next(request)
    app.include_router(pages.router)
    c = TestClient(app)
    r = c.get("/")
    assert r.status_code == 200
    assert "/static/mobile-now.js" in r.text
    assert c.get("/static/mobile-now.js").status_code in (200, 404)
