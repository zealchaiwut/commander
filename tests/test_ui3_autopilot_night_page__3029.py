"""AC tests for #3029 autopilot night page routes (in-process, no live HTTP)."""
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from routers import pages  # noqa: E402


def _client():
    app = FastAPI()
    app.include_router(pages.router)
    return TestClient(app)


def test_autopilot_route_serves_night_page():
    r = _client().get("/autopilot")
    assert r.status_code == 200
    assert 'data-ref="ap.night"' in r.text


def test_autopilot_by_id_route_serves_night_page():
    r = _client().get("/autopilot/ap-123")
    assert r.status_code == 200
    assert 'data-ref="ap.night"' in r.text


def test_overview_links_to_autopilot():
    app = FastAPI()

    @app.middleware("http")
    async def _rid(request, call_next):
        request.state.request_id = "t"
        return await call_next(request)

    app.include_router(pages.router)
    r = TestClient(app).get("/")
    assert r.status_code == 200
    assert 'href="/autopilot"' in r.text
