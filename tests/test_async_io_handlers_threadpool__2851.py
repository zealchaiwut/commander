"""Issue #2851 — threadpool limit, /api/version under load, /api/board pure-local."""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))

import server as srv  # noqa: E402
import db  # noqa: E402
import github_client  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

PROJECT = "zealchaiwut/commander"


def test_threadpool__env_sets_limiter():
    import anyio
    import anyio.to_thread
    from threadpool import setup_threadpool, threadpool_size

    assert threadpool_size({}) == 100
    assert threadpool_size({"COMMANDER_THREADPOOL": "bogus"}) == 100

    async def run():
        limiter = anyio.to_thread.current_default_thread_limiter()
        old = limiter.total_tokens
        try:
            assert setup_threadpool({"COMMANDER_THREADPOOL": "73"}) == 73
            assert limiter.total_tokens == 73
            assert setup_threadpool({}) == 100
            assert limiter.total_tokens == 100
        finally:
            limiter.total_tokens = old

    anyio.run(run)


def test_threadpool__version_fast_under_40_slow_handlers():
    import asyncio
    import httpx
    import anyio.to_thread
    from fastapi import FastAPI
    from threadpool import setup_threadpool

    app = FastAPI()

    @app.get("/slow")
    def slow():
        time.sleep(2)
        return {}

    from routers import system as system_router
    app.include_router(system_router.router)

    async def run():
        setup_threadpool({"COMMANDER_THREADPOOL": "100"})
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            slow_tasks = [asyncio.create_task(c.get("/slow")) for _ in range(40)]
            await asyncio.sleep(0.3)
            t0 = time.monotonic()
            r = await c.get("/api/version")
            elapsed = time.monotonic() - t0
            await asyncio.gather(*slow_tasks)
            return r.status_code, elapsed

    status, elapsed = asyncio.run(run())
    assert status == 200
    assert elapsed < 0.5, elapsed


def test_threadpool__board_no_gh_or_git_in_request_path(tmp_path):
    import projects

    def boom(*a, **k):
        pytest.fail("gh/git helper called from /api/board")

    pj = tmp_path / "projects.json"
    pj.write_text(json.dumps([{"repo": PROJECT, "name": "Commander", "icon": "ti-folder",
                               "color": "blue", "active_sprints": {}}]))
    db.init_db()
    db.set_sync_etag(f"issues:{PROJECT}", "e")
    with patch.object(projects, "PROJECTS_FILE", pj), \
         patch.object(github_client, "_run", boom), \
         patch.object(github_client, "_run_json", boom, create=True), \
         patch.object(github_client.subprocess, "run", boom), \
         patch.object(subprocess, "run", boom), \
         patch.object(subprocess, "check_output", boom), \
         patch.object(subprocess, "Popen", boom):
        client = TestClient(srv.app)
        r = client.get(f"/api/board?project={PROJECT}")
        assert r.status_code == 200, r.text[:300]
        assert "sections" in r.json()
