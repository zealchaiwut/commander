"""Issue #2923 — hot endpoints served from a background-refreshed snapshot."""
from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))
sys.path.insert(0, str(_ROOT))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

from fastapi.testclient import TestClient  # noqa: E402

import snapshot_cache  # noqa: E402

VALID_TL = "sprint-5"


def _stub(monkeypatch, state):
    """Patch every underlying loader with a counter-backed stub."""
    from routers import running as running_r, sidebar, status as status_r
    from routers import status_projects, status_service, timeline_service
    from services.sprint_manager import dispatch_runner

    calls = {"n": 0}

    def bump():
        calls["n"] += 1
        if state.get("fail"):
            raise RuntimeError("boom")

    monkeypatch.setattr(status_projects, "build_projects_status",
                        lambda app, p: (bump(), {"projects": []})[1])
    monkeypatch.setattr(status_service, "build_status",
                        lambda: {"v": state["v"], "sprints": []})
    monkeypatch.setattr(status_r, "_active_overnight_queue", lambda: None)
    monkeypatch.setattr(status_r, "all_project_repos", lambda: [])
    monkeypatch.setattr(sidebar, "_build_sidebar",
                        lambda: (bump(), {"v": state["v"], "items": []})[1])
    monkeypatch.setattr(running_r, "build_running_snapshot",
                        lambda p: (bump(), {"v": state["v"], "running": []})[1])
    monkeypatch.setattr(running_r, "add_stale", lambda s, r: s)
    monkeypatch.setattr(dispatch_runner, "run_state",
                        lambda rid, root: (bump(), {"run_id": rid, "v": state["v"]})[1])
    monkeypatch.setattr(timeline_service, "get_timeline",
                        lambda l, p: (bump(), {"label": l, "v": state["v"]})[1])
    return calls


URLS = ["/api/status", "/api/sidebar", "/api/running?project=own/a",
        "/api/sprints/dispatch/r1", f"/api/sprints/{VALID_TL}/timeline?project=own/a"]


@pytest.fixture
def client():
    import server
    snapshot_cache.stop()
    snapshot_cache.start()
    yield TestClient(server.app)
    snapshot_cache.stop()


def test_ac1_snapshot_holds_all_five_endpoints(client, monkeypatch):
    _stub(monkeypatch, {"v": 1})
    for u in URLS:
        assert client.get(u).status_code == 200
    kinds = {k[0] for k in snapshot_cache._entries}
    assert kinds == {"status", "sidebar", "running", "dispatch", "timeline"}


def test_ac2_background_task_refreshes_and_cancels_cleanly(client, monkeypatch):
    state = {"v": 1}
    _stub(monkeypatch, state)
    assert client.get("/api/sidebar").json()["v"] == 1
    state["v"] = 2

    async def go():
        t = asyncio.create_task(snapshot_cache.run_loop(0.05))
        await asyncio.sleep(0.4)
        t.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t

    asyncio.run(go())
    assert client.get("/api/sidebar").json()["v"] == 2


def test_ac2_start_stop_toggle_and_clear():
    snapshot_cache.start()
    snapshot_cache.serve(("x",), lambda: 1)
    assert snapshot_cache.enabled() and snapshot_cache._entries
    snapshot_cache.stop()
    assert not snapshot_cache.enabled() and not snapshot_cache._entries


def test_ac3_handlers_do_no_work_after_warmup(client, monkeypatch):
    state = {"v": 1}
    calls = _stub(monkeypatch, state)
    for u in URLS:
        client.get(u)
    n = calls["n"]

    def boom(*a, **k):
        raise AssertionError("work done in request path")

    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    monkeypatch.setattr(subprocess, "check_output", boom)
    state["fail"] = True  # any loader call would raise
    for u in URLS:
        r = client.get(u)
        assert r.status_code == 200, u
    assert calls["n"] == n


def test_ac4_failed_refresh_keeps_last_good_and_logs(client, monkeypatch, caplog):
    state = {"v": 1}
    _stub(monkeypatch, state)
    for u in URLS:
        client.get(u)
    state["fail"] = True
    state["v"] = 99
    with caplog.at_level(logging.ERROR, logger="snapshot_cache"):
        snapshot_cache.refresh_all()  # must not raise
    for u in URLS:
        r = client.get(u)
        assert r.status_code == 200
    assert client.get("/api/sidebar").json()["v"] == 1


def test_ac4_failed_refresh_error_is_logged(monkeypatch, caplog):
    snapshot_cache.stop(); snapshot_cache.start()
    state = {"n": 0}

    def loader():
        state["n"] += 1
        if state["n"] > 1:
            raise RuntimeError("refresh down")
        return {"ok": 1}

    try:
        snapshot_cache.serve(("k",), loader)
        with caplog.at_level(logging.ERROR, logger="snapshot_cache"):
            snapshot_cache.refresh_all()
        assert any("refresh down" in (r.exc_text or "") or "keeping last good" in r.getMessage()
                   for r in caplog.records)
        assert snapshot_cache.serve(("k",), loader) == {"ok": 1}
    finally:
        snapshot_cache.stop()


def test_ac5_first_request_before_refresh_is_valid(client, monkeypatch):
    _stub(monkeypatch, {"v": 1})
    snapshot_cache.clear()
    for u in URLS:
        r = client.get(u)
        assert r.status_code == 200, u


def test_ac6_payload_identical_to_uncached(monkeypatch):
    import server
    state = {"v": 7}
    _stub(monkeypatch, state)
    snapshot_cache.stop()
    c = TestClient(server.app)
    plain = {u: c.get(u).json() for u in URLS}
    snapshot_cache.start()
    try:
        cached = {u: c.get(u).json() for u in URLS}
    finally:
        snapshot_cache.stop()
    assert plain == cached


def test_ac6_cached_404_is_preserved(client, monkeypatch):
    from services.sprint_manager import dispatch_runner
    monkeypatch.setattr(dispatch_runner, "run_state", lambda rid, root: None)
    assert client.get("/api/sprints/dispatch/nope").status_code == 404
    assert client.get("/api/sprints/dispatch/nope").status_code == 404
