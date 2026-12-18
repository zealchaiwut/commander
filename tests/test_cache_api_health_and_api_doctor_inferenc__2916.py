"""Tests for issue #2916: cache /api/health (15s) and /api/doctor (10min).

In-process TestClient (no ``with`` block), probes monkeypatched, clock offset
monkeypatched (no sleeping, no live HTTP, no live inference).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))


@pytest.fixture()
def srv():
    import server as s  # noqa: PLC0415
    return s


@pytest.fixture()
def client(srv):
    from fastapi.testclient import TestClient  # noqa: PLC0415
    return TestClient(srv.app)


@pytest.fixture()
def clock(monkeypatch):
    """Real monotonic clock plus a controllable offset."""
    real = time.monotonic
    state = {"offset": 0.0}
    monkeypatch.setattr(time, "monotonic", lambda: real() + state["offset"])
    return state


@pytest.fixture()
def health_calls(srv, monkeypatch, clock):
    calls = {"n": 0}

    def gh():
        calls["n"] += 1
        return {"authorized": True, "scopes": []}

    monkeypatch.setattr(srv, "_health_collect_gh_auth_scopes", gh)
    monkeypatch.setattr(srv, "_health_collect_disk", lambda: {"free_gb": 50, "total_gb": 100, "free_percent": 50.0})
    monkeypatch.setattr(srv, "_health_collect_sprints", lambda: {})
    monkeypatch.setattr(srv, "_health_collect_orphan_pids", lambda: {"count": 0, "pids": []})
    monkeypatch.setattr(srv, "_health_collect_recent_dispatches", lambda: [])
    monkeypatch.setattr(srv, "_health_cache", None)
    return calls


@pytest.fixture()
def doctor_calls(monkeypatch, clock):
    import doctor  # noqa: PLC0415
    from routers import doctor_service  # noqa: PLC0415

    calls = {"n": 0}

    def fake():
        calls["n"] += 1
        return {"ok": True, "exit_code": 0, "checks": [], "failures": [], "run": calls["n"]}

    monkeypatch.setattr(doctor, "run_doctor", fake)
    monkeypatch.setattr(doctor_service, "_doctor_cache", None)
    return calls


def test_health_cache_hit_within_15s(client, health_calls, clock):
    r1 = client.get("/api/health")
    clock["offset"] += 14
    r2 = client.get("/api/health")
    assert r1.status_code == r2.status_code == 200
    assert r1.json() == r2.json()
    assert health_calls["n"] == 1


def test_health_cache_expires_after_15s(client, health_calls, clock):
    client.get("/api/health")
    clock["offset"] += 16
    client.get("/api/health")
    assert health_calls["n"] == 2


def test_doctor_cache_hit_within_10_min(client, doctor_calls, clock):
    r1 = client.get("/api/doctor")
    clock["offset"] += 599
    r2 = client.get("/api/doctor")
    assert r1.json() == r2.json()
    assert doctor_calls["n"] == 1


def test_doctor_fresh_bypasses_and_refreshes_cache(client, doctor_calls):
    client.get("/api/doctor")
    r = client.get("/api/doctor?fresh=1")
    assert doctor_calls["n"] == 2
    assert r.json()["run"] == 2
    r3 = client.get("/api/doctor")
    assert doctor_calls["n"] == 2
    assert r3.json()["run"] == 2


def test_doctor_cache_expires_after_10_min(client, doctor_calls, clock):
    client.get("/api/doctor")
    clock["offset"] += 601
    r = client.get("/api/doctor")
    assert doctor_calls["n"] == 2
    assert r.json()["run"] == 2
