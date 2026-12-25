"""Tests for #3111: GitHub sync loop must not block the event loop."""
from __future__ import annotations

import asyncio
import os
import sqlite3
import sys
import threading
import time
import types
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

import github_events_sync as ges  # noqa: E402


def _slow_fake(delay, calls, threads, status=200):
    def _f(repo, *a, **kw):
        calls.append(repo)
        threads.append(threading.current_thread())
        time.sleep(delay)
        return {"status": status}
    return _f


def _install(monkeypatch, delay, calls, threads, status=200):
    monkeypatch.setattr(ges, "sync_issues_mirror", _slow_fake(delay, calls, threads, status))
    monkeypatch.setattr(ges, "reconcile_closed_issues", _slow_fake(delay, calls, threads))
    monkeypatch.setitem(sys.modules, "github_milestones",
                        types.SimpleNamespace(sync_milestones_mirror=_slow_fake(delay, calls, threads)))
    so = types.SimpleNamespace(reconcile_signed_off_labels=lambda repo: time.sleep(delay))
    import routers
    monkeypatch.setattr(routers, "signoff_service", so, raising=False)
    monkeypatch.setitem(sys.modules, "routers.signoff_service", so)
    monkeypatch.setattr(ges, "_sweep_lock", None)


def test_event_loop_stays_responsive_during_sweep(monkeypatch):
    """AC1/AC6: with a 0.3s-per-call fake GitHub, loop heartbeat lag stays tiny."""
    calls, threads = [], []
    _install(monkeypatch, 0.3, calls, threads)
    inv = []
    monkeypatch.setattr(ges, "_invalidate_board_on_loop", lambda r: inv.append(r))

    async def run():
        lags = []
        task = asyncio.create_task(ges.run_issues_sync_loop(["a/x", "b/y"], iterations=1))
        last = time.monotonic()
        while not task.done():
            await asyncio.sleep(0.02)
            now = time.monotonic()
            lags.append(now - last)
            last = now
        await task
        return max(lags)

    worst = asyncio.run(run())
    assert len(calls) >= 4  # work actually happened
    assert worst < 0.25, worst
    main = threading.main_thread()
    assert all(t is not main for t in threads)


def test_health_endpoint_fast_during_sweep(monkeypatch):
    """AC6: /api/health answers < 0.5s while sweep with slow fake runs."""
    import httpx
    from fastapi import FastAPI
    app = FastAPI()

    @app.get("/api/health")
    async def health():
        return {"ok": True}

    calls, threads = [], []
    _install(monkeypatch, 3.0, calls, threads)
    monkeypatch.setattr(ges, "_invalidate_board_on_loop", lambda r: None)

    async def run():
        task = asyncio.create_task(ges.run_issues_sync_loop(["a/x"], iterations=1))
        await asyncio.sleep(0.2)  # sweep is mid-call
        assert not task.done()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            t0 = time.monotonic()
            r = await c.get("/api/health")
            dt = time.monotonic() - t0
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        return r, dt

    r, dt = asyncio.run(run())
    assert r.status_code == 200
    assert dt < 0.5, dt


def test_repo_and_step_order_preserved(monkeypatch):
    calls, threads = [], []
    _install(monkeypatch, 0.0, calls, threads)
    monkeypatch.setattr(ges, "_invalidate_board_on_loop", lambda r: None)
    monkeypatch.setattr(ges, "RECONCILE_EVERY_SWEEPS", 1)
    asyncio.run(ges.run_issues_sync_loop(["a/x", "b/y"], iterations=1))
    # per repo: issues, milestones, reconcile; repos in order
    assert calls == ["a/x", "a/x", "a/x", "b/y", "b/y", "b/y"]


def test_only_one_sweep_at_a_time(monkeypatch):
    calls, threads = [], []
    _install(monkeypatch, 0.05, calls, threads)
    monkeypatch.setattr(ges, "_invalidate_board_on_loop", lambda r: None)
    active = {"n": 0, "max": 0}
    orig = ges.sync_issues_mirror

    def tracked(repo, *a, **kw):
        active["n"] += 1
        active["max"] = max(active["max"], active["n"])
        try:
            return orig(repo)
        finally:
            active["n"] -= 1
    monkeypatch.setattr(ges, "sync_issues_mirror", tracked)

    async def run():
        await asyncio.gather(
            ges.run_issues_sync_loop(["a/x"], iterations=1),
            ges.run_issues_sync_loop(["b/y"], iterations=1),
        )
    asyncio.run(run())
    assert active["max"] == 1


def test_disk_io_error_still_stops_loop(monkeypatch, tmp_path):
    import db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    c = sqlite3.connect(str(tmp_path / "t.db")); c.execute("create table t(i)"); c.commit(); c.close()
    calls, threads = [], []
    _install(monkeypatch, 0.0, calls, threads)

    def boom(repo, *a, **kw):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(ges, "sync_issues_mirror", boom)
    with pytest.raises(RuntimeError):
        asyncio.run(ges.run_issues_sync_loop(["a/x"], iterations=1))


def test_cancellation_at_shutdown(monkeypatch):
    calls, threads = [], []
    _install(monkeypatch, 0.0, calls, threads)
    monkeypatch.setattr(ges, "_invalidate_board_on_loop", lambda r: None)
    monkeypatch.setattr(ges, "get_sync_interval", lambda: 60)

    async def run():
        t = asyncio.create_task(ges.run_issues_sync_loop(["a/x"]))
        await asyncio.sleep(0.2)
        t.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t
    asyncio.run(run())


def test_board_invalidation_runs_on_event_loop_thread(monkeypatch):
    """AC4/AC7: changed issue (200) invalidates board, on loop thread; 304 doesn't."""
    for status, expect in ((200, ["a/x"]), (304, [])):
        calls, threads = [], []
        _install(monkeypatch, 0.0, calls, threads, status=status)
        seen = []
        inv_mod = types.SimpleNamespace(
            invalidate_board=lambda repo: seen.append((repo, threading.current_thread())))
        monkeypatch.setitem(sys.modules, "board_cache", inv_mod)

        async def run():
            await ges.run_issues_sync_loop(["a/x"], iterations=1)
            return threading.current_thread()
        loop_thread = asyncio.run(run())
        assert [r for r, _ in seen] == expect
        assert all(t is loop_thread for _, t in seen)
        monkeypatch.setattr(ges, "_sweep_lock", None)
