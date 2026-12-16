"""Issue #2923 — in-process load test for the snapshot-served endpoints."""
from __future__ import annotations

import os
import statistics
import sys
import threading
import time
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))
sys.path.insert(0, str(_ROOT))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

from fastapi.testclient import TestClient  # noqa: E402

import snapshot_cache  # noqa: E402

URLS = {
    "status": "/api/status",
    "sidebar": "/api/sidebar",
    "running": "/api/running?project=own/a",
    "dispatch": "/api/sprints/dispatch/r1",
    "timeline": "/api/sprints/sprint-5/timeline?project=own/a",
}
N = 50


def _slow(payload):
    def f(*a, **k):
        time.sleep(0.05)  # simulated expensive build; only paid on refresh
        return payload
    return f


@pytest.fixture
def client(monkeypatch):
    import server
    from routers import running as running_r, sidebar, status as status_r
    from routers import status_projects, status_service, timeline_service
    from services.sprint_manager import dispatch_runner

    monkeypatch.setattr(status_projects, "build_projects_status", _slow({"projects": []}))
    monkeypatch.setattr(status_service, "build_status", _slow({"sprints": []}))
    monkeypatch.setattr(status_r, "_active_overnight_queue", lambda: None)
    monkeypatch.setattr(status_r, "all_project_repos", lambda: [])
    monkeypatch.setattr(sidebar, "_build_sidebar", _slow({"items": []}))
    monkeypatch.setattr(running_r, "build_running_snapshot", _slow({"running": []}))
    monkeypatch.setattr(running_r, "add_stale", lambda s, r: s)
    monkeypatch.setattr(dispatch_runner, "run_state", _slow({"run_id": "r1"}))
    monkeypatch.setattr(timeline_service, "get_timeline", _slow({"issues": []}))
    snapshot_cache.stop()
    snapshot_cache.start()
    c = TestClient(server.app)
    for u in URLS.values():  # deterministic warm-up
        assert c.get(u).status_code == 200
    yield c
    snapshot_cache.stop()


def _p95(xs):
    return statistics.quantiles(xs, n=20)[-1]


@pytest.mark.parametrize("name", list(URLS))
def test_p95_under_300ms(client, name):
    lat = []
    for _ in range(N):
        t = time.perf_counter()
        assert client.get(URLS[name]).status_code == 200
        lat.append(time.perf_counter() - t)
    assert _p95(lat) < 0.3


def test_status_under_500ms_with_two_concurrent_sprint_runs(client):
    lat, stop = [], threading.Event()

    def sprint_run():
        c = TestClient(client.app)
        while not stop.is_set():
            for k in ("running", "dispatch", "timeline", "sidebar"):
                c.get(URLS[k])

    ts = [threading.Thread(target=sprint_run) for _ in range(2)]
    for t in ts:
        t.start()
    try:
        for _ in range(N):
            t0 = time.perf_counter()
            assert client.get(URLS["status"]).status_code == 200
            lat.append(time.perf_counter() - t0)
    finally:
        stop.set()
        for t in ts:
            t.join()
    assert max(lat) < 0.5
