"""Issue #2935: mobile Retry bottom sheet. Behavioural JS via node; backend contract in-process."""
import os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")


def test_frontend_behaviour_suite_passes():
    r = subprocess.run(["node", "--test", "tests/frontend/mobile-retry-sheet-2935.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_retry_child_endpoint_accepts_sheet_payload():
    from unittest.mock import patch
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers import sprints
    app = FastAPI(); app.include_router(sprints.router)
    with patch.object(sprints.sprints_service, "retry_child", return_value={"child": "sprint-9.1"}) as rc, \
         patch.object(sprints, "invalidate_board"):
        r = TestClient(app).post("/api/sprints/sprint-9/retry-child",
                                 json={"project": "o/r", "tickets": [12], "mode": "ticket", "note": "n"})
    assert r.status_code == 200
    rc.assert_called_once_with("sprint-9", "o/r", [12], "ticket", "n")


def test_project_page_serves_retry_sheet_script():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers import pages
    app = FastAPI()

    @app.middleware("http")
    async def rid(request, call_next):
        request.state.request_id = "t"
        return await call_next(request)
    app.include_router(pages.router)
    r = TestClient(app).get("/project/commander/sprint-mgmt")
    assert r.status_code == 200 and "/static/mobile-retry-sheet.js" in r.text
