"""Issue #2849 — per-request timing, /api/debug/slow, gh_ms, bounded buffer."""
import logging
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))

import request_timing  # noqa: E402
import server as srv  # noqa: E402
import github_client  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@srv.app.get("/__t2849/sleep/{ms}")
def _sleep_route(ms: int):
    time.sleep(ms / 1000)
    return {"ok": True}


@srv.app.get("/__t2849/gh")
def _gh_route():
    return {"out": github_client._run("version")}


@pytest.fixture
def client():
    request_timing._reset()
    return TestClient(srv.app)


def _route(data, key):
    return data["routes"][key]


def test_request_timing__p95_and_max_reported(client):
    for _ in range(5):
        assert client.get("/__t2849/sleep/120").status_code == 200
    data = client.get("/api/debug/slow").json()
    r = _route(data, "GET /__t2849/sleep/{ms}")  # template, not concrete path
    assert r["count"] == 5
    assert 100 <= r["p95"] < 600
    assert 100 <= r["max"] < 600
    assert r["max"] >= r["p95"] >= r["p50"] > 0
    assert len(r["slowest"]) == 5
    # window param accepted
    assert client.get("/api/debug/slow?window=15m").json()["routes"]
    assert client.get("/api/debug/slow?window=xyz").status_code == 422


def test_request_timing__warning_over_500ms(client, caplog):
    with caplog.at_level(logging.WARNING, logger="commander.request_timing"):
        client.get("/__t2849/sleep/20")
        assert not [r for r in caplog.records if "__t2849" in r.getMessage()]
        client.get("/__t2849/sleep/600")
    msgs = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any("/__t2849/sleep/{ms}" in m and "duration_ms=" in m for m in msgs)


def test_request_timing__gh_ms_reported(client):
    def fake_run(cmd, **kw):
        time.sleep(0.05)
        return subprocess.CompletedProcess(cmd, 0, stdout="gh version x\n", stderr="")

    with patch.object(github_client.subprocess, "run", side_effect=fake_run):
        assert client.get("/__t2849/gh").status_code == 200
    data = client.get("/api/debug/slow").json()
    entry = _route(data, "GET /__t2849/gh")["slowest"][0]
    assert entry["gh_ms"] > 0
    assert entry["gh_ms"] <= entry["duration_ms"] + 1
    assert any(e["gh_ms"] > 0 for e in data["slowest"])


def test_request_timing__buffer_bounded_at_2000(client):
    assert request_timing.BUFFER_SIZE == 2000
    for i in range(2105):
        request_timing.record("GET", "/x", 200, 1.0, 0.0)
    assert len(request_timing._buffer) == 2000
    assert client.get("/api/debug/slow").json()["buffer_size"] == 2000
