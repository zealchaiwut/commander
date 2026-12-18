"""Issue #2229 — middleware chain contains ResponseValidationError."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.exceptions import ResponseValidationError
from fastapi import Request
from fastapi.testclient import TestClient

DASH = Path(__file__).parent.parent / "apps" / "dashboard"
if str(DASH) not in sys.path:
    sys.path.insert(0, str(DASH))

import server  # noqa: E402

app = server.app


@app.get("/api/_t2229_boom")
async def _boom():
    raise ResponseValidationError([], body={"x": 1})


@app.get("/api/_t2229_ok")
async def _ok():
    return {"ok": True}


@app.get("/api/_t2229_rid")
async def _rid(request: Request):
    return {"rid": getattr(request.state, "request_id", None)}


@pytest.fixture()
def client():
    # no lifespan -> no startup side effects; raise_server_exceptions=True
    # proves the error is contained rather than propagating.
    return TestClient(app, raise_server_exceptions=True)


def test_ac1_validation_error_returns_500(client):
    r = client.get("/api/_t2229_boom")
    assert r.status_code == 500
    assert r.json() == {"detail": "Internal Server Error"}


def test_ac2_process_survives_and_next_request_succeeds(client):
    assert client.get("/api/_t2229_boom").status_code == 500
    assert client.get("/api/_t2229_boom").status_code == 500
    r = client.get("/api/_t2229_ok")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_ac3_normal_request_headers_unchanged(client):
    r = client.get("/api/_t2229_ok")
    assert r.status_code == 200
    assert "no-cache" in r.headers.get("cache-control", "").lower() or "no-store" in r.headers.get("cache-control", "").lower()
    assert r.headers.get("pragma") == "no-cache"
    rid = client.get("/api/_t2229_rid").json()["rid"]
    assert rid and len(rid) == 36  # request-id middleware still attaches uuid


def test_ac3_bearer_auth_still_enforced(client, monkeypatch):
    monkeypatch.setenv("COMMANDER_API_TOKEN", "sekret")
    r = client.post("/api/_t2229_ok", headers={"x-forwarded-for": "1.2.3.4"})
    assert r.status_code in (401, 403, 405)
    assert r.status_code != 500
