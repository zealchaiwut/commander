"""Issue #3046: sprint label batch endpoints must not block the event loop."""
import asyncio
import inspect
import sys
import time
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi import FastAPI

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))
from routers import sprint_labels  # noqa: E402
import github_client  # noqa: E402


def _app():
    app = FastAPI()
    app.include_router(sprint_labels.router)

    @app.get("/ping")
    async def ping():
        return {"ok": True}

    return app


def test_handlers_not_async_def():
    """AC1/AC2: no coroutine handler in the router that could block the loop."""
    for route in sprint_labels.router.routes:
        assert not inspect.iscoroutinefunction(route.endpoint), route.path


@pytest.mark.asyncio
async def test_other_request_answered_during_slow_batch():
    """AC3: ping returns while a slow fake gh batch is in progress."""
    def slow_assign(*a, **k):
        time.sleep(1.5)

    done = {}
    with patch.object(github_client, "assign_sprint_by_label", side_effect=slow_assign), \
         patch.object(github_client, "get_repo_for_operation", return_value="o/r"), \
         patch.object(sprint_labels, "invalidate_board"):
        transport = httpx.ASGITransport(app=_app())
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            async def batch():
                r = await c.post("/api/sprints/batch-labels", json={
                    "changes": [{"issue_num": 1, "sprint_label": "sprint-3"}]})
                done["batch"] = time.monotonic()
                return r

            t0 = time.monotonic()
            task = asyncio.create_task(batch())
            await asyncio.sleep(0.2)
            r2 = await c.get("/ping")
            ping_done = time.monotonic()
            assert r2.status_code == 200
            assert "batch" not in done, "ping was blocked until batch finished"
            assert ping_done - t0 < 1.0
            r1 = await task
            assert r1.json()["applied"] == 1
