"""Issue #3113 — History response must not wait for the reconcile."""
import asyncio
import sys
import time
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))

import server as srv  # noqa: E402
from routers import sprint_history, sprint_reconcile_service as rs  # noqa: E402

PROJECT = "zealchaiwut/commander"
PAGE = {"sprints": [], "offset": 0, "limit": 20, "total": 0}


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("COMMANDER_DISABLE_AUTO_RECONCILE", raising=False)
    rs._last_reconcile_at.clear()
    rs._reconcile_in_flight.clear()
    monkeypatch.setattr(rs, "_RECONCILE_START_DELAY_SECONDS", 0.05)
    monkeypatch.setattr(sprint_history.sprint_history_service, "get_sprint_history", lambda **k: dict(PAGE))
    monkeypatch.setattr("routers.counts_service.needs_attention_count", lambda r: 0)
    yield
    rs._last_reconcile_at.clear()
    rs._reconcile_in_flight.clear()


def _client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=srv.app), base_url="http://localhost")


def test_slow_reconcile_does_not_hold_response():
    """AC2+AC5: 5 s reconcile, full response < 1 s via the real app + middleware."""
    started = []

    async def slow(project, broadcast=None):
        started.append(project)
        await asyncio.sleep(5)

    async def go():
        with patch.object(rs, "reconcile_project_background", slow):
            async with _client() as c:
                t = time.monotonic()
                r = await c.get("/api/sprints/history", params={"project": PROJECT})
                elapsed = time.monotonic() - t
                body = r.json()
                # response complete before reconcile began
                assert not started
                await asyncio.sleep(0.3)
                assert started == [PROJECT]
            for t_ in list(rs._reconcile_tasks):
                t_.cancel()
        return r, elapsed, body

    r, elapsed, body = asyncio.run(go())
    assert r.status_code == 200
    assert elapsed < 1.0
    assert body["sprints"] == [] and body["needs_attention_count"] == 0


def test_five_requests_start_one_reconcile():
    """AC3+AC6."""
    calls = []

    async def rec(project, broadcast=None):
        calls.append(project)
        await asyncio.sleep(0.2)

    async def go():
        with patch.object(rs, "reconcile_project_background", rec):
            async with _client() as c:
                for _ in range(5):
                    assert (await c.get("/api/sprints/history", params={"project": PROJECT})).status_code == 200
                await asyncio.sleep(0.6)
                # finished; still throttled within 5 minutes
                assert (await c.get("/api/sprints/history", params={"project": PROJECT})).status_code == 200
                await asyncio.sleep(0.3)

    asyncio.run(go())
    assert calls == [PROJECT]
    assert rs._RECONCILE_TTL_SECONDS == 300.0


def test_reconcile_allowed_again_after_ttl():
    calls = []

    async def rec(project, broadcast=None):
        calls.append(project)

    async def go():
        with patch.object(rs, "reconcile_project_background", rec):
            assert rs.schedule_reconcile(PROJECT) is True
            assert rs.schedule_reconcile(PROJECT) is False
            await asyncio.sleep(0.2)
            rs._last_reconcile_at[PROJECT] = time.monotonic() - 301
            assert rs.schedule_reconcile(PROJECT) is True
            await asyncio.sleep(0.2)

    asyncio.run(go())
    assert calls == [PROJECT, PROJECT]


def test_results_still_reach_open_page_via_broadcast(monkeypatch):
    """AC4: the broadcast callable handed to the reconcile reaches the SSE broadcaster."""
    sent = []

    async def fake_broadcast(data):
        sent.append(data)

    async def rec(project, broadcast=None):
        await broadcast({"type": "sprint_reconciled", "project": project})

    monkeypatch.setattr(srv, "broadcast", fake_broadcast)

    async def go():
        with patch.object(rs, "reconcile_project_background", rec):
            async with _client() as c:
                await c.get("/api/sprints/history", params={"project": PROJECT})
                await asyncio.sleep(0.3)

    asyncio.run(go())
    assert sent == [{"type": "sprint_reconciled", "project": PROJECT}]
