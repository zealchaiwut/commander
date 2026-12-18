"""Behavioral AC tests for GET /api/version (#2698). No lifespan, no live HTTP."""
from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI, Request
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

import server  # noqa: E402
from routers import system_service as ss  # noqa: E402

ALLOWED = {"runs", "status", "events", "dispatch_log", "retry_child",
           "usage_summary", "llm_slots", "overnight_queue"}


@pytest.fixture
def client():
    return TestClient(server.app)  # no `with` -> lifespan not run


def test_ac1_exact_keys_200(client):
    r = client.get("/api/version")
    assert r.status_code == 200
    assert set(r.json()) == {"sha", "branch", "env", "started_at", "capabilities"}


def test_ac2_sha_branch_nonempty_and_unknown_fallback(client, monkeypatch):
    d = client.get("/api/version").json()
    assert isinstance(d["sha"], str) and d["sha"]
    assert isinstance(d["branch"], str) and d["branch"]
    monkeypatch.setattr(server, "_GIT_SHA", "")
    monkeypatch.setattr(server, "_GIT_BRANCH", None)
    d = client.get("/api/version").json()
    assert d["sha"] == "unknown" and d["branch"] == "unknown"


@pytest.mark.parametrize("raw,expected", [
    ("prd", "prd"), ("uat", "uat"), ("dev", "dev"),
    (None, "dev"), ("", "dev"), ("staging", "dev"),
])
def test_ac3_env_resolution_unit(raw, expected):
    assert ss.resolve_env(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("prd", "prd"), ("uat", "uat"), ("dev", "dev"), ("bogus", "dev"), (None, "dev"),
])
def test_ac3_env_via_endpoint(client, monkeypatch, raw, expected):
    if raw is None:
        monkeypatch.delenv("ENVIRONMENT", raising=False)
    else:
        monkeypatch.setenv("ENVIRONMENT", raw)
    assert client.get("/api/version").json()["env"] == expected


def test_ac4_started_at_iso_utc_and_stable(client):
    a = client.get("/api/version").json()["started_at"]
    b = client.get("/api/version").json()["started_at"]
    assert a == b
    dt = datetime.fromisoformat(a)
    assert dt.utcoffset().total_seconds() == 0


def test_ac5_capabilities_subset_of_allowed(client):
    caps = client.get("/api/version").json()["capabilities"]
    assert isinstance(caps, list) and all(isinstance(c, str) for c in caps)
    assert set(caps) <= ALLOWED
    assert set(ss.CAPABILITY_ROUTES) == ALLOWED


def test_ac6_absent_routes_omitted_without_error():
    app = FastAPI()

    @app.get("/api/status")
    def _s():
        return {}

    c = TestClient(app)
    app.include_router(_mini_version_router())
    r = c.get("/api/version")
    assert r.status_code == 200
    assert r.json()["capabilities"] == ["status"]


def _mini_version_router():
    rt = APIRouter()

    @rt.get("/api/version")
    def v(request: Request):
        return ss.get_version(request.app)

    return rt


def test_ac7_registry_maps_name_to_method_and_path():
    for name, val in ss.CAPABILITY_ROUTES.items():
        method, path = val
        assert method in {"GET", "POST"} and path.startswith("/api/")


def test_ac8_every_returned_capability_route_registered(client):
    caps = client.get("/api/version").json()["capabilities"]
    keys = set(ss.iter_route_keys(server.app.routes))
    for c in caps:
        assert ss.CAPABILITY_ROUTES[c] in keys, c


def test_capabilities_match_registered_routes_exactly(client):
    keys = set(ss.iter_route_keys(server.app.routes))
    expected = {n for n, k in ss.CAPABILITY_ROUTES.items() if k in keys}
    assert set(client.get("/api/version").json()["capabilities"]) == expected


def test_ac11_no_db_or_subprocess_at_request_time(client, monkeypatch):
    import subprocess, sqlite3

    def boom(*a, **k):
        raise AssertionError("side effect at request time")

    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    monkeypatch.setattr(sqlite3, "connect", boom)
    assert client.get("/api/version").status_code == 200
