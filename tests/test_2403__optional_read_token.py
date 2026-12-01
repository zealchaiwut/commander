"""Issue #2403: optional read-token mode for GET and SSE endpoints.

Default (COMMANDER_REQUIRE_READ_TOKEN unset) leaves every GET/SSE route open.
When enabled, /api/* and /events need a bearer token; /api/health is exempt;
SSE routes also accept ?token= because EventSource cannot set headers.
TestClient is used without a ``with`` block; no live HTTP.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))

from fastapi.testclient import TestClient  # noqa: E402
from starlette.requests import Request  # noqa: E402

import server as srv  # noqa: E402
from routers import auth  # noqa: E402

TOKEN = "read-s3cret"
REMOTE = ("203.0.113.9", 5000)

# Non-streaming GET routes (SSE routes are checked at gate level to avoid hanging).
GET_ROUTES = ["/api/health", "/api/environment", "/api/repo/config", "/api/gh-auth-status"]


def _client(host=REMOTE):
    return TestClient(srv.app, raise_server_exceptions=False, client=host)


def _req(path, query=b"", headers=None, client=REMOTE, method="GET"):
    hdrs = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({
        "type": "http", "method": method, "path": path, "query_string": query,
        "headers": hdrs, "client": client, "scheme": "http", "server": ("t", 80),
    })


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in ("COMMANDER_REQUIRE_READ_TOKEN", "COMMANDER_READ_TOKEN", "COMMANDER_API_TOKEN"):
        monkeypatch.delenv(k, raising=False)


@pytest.mark.parametrize("path", GET_ROUTES)
def test_default_off_get_routes_open(path):
    assert _client().get(path).status_code not in (401, 503)


@pytest.mark.parametrize("path", ["/api/environment", "/events", "/api/sprints/s/live/stream",
                                  "/api/tickets/bulk/j/stream", "/api/sprints/s/finish-stream"])
def test_default_off_gate_passes_everything(path, monkeypatch):
    monkeypatch.setenv("COMMANDER_API_TOKEN", TOKEN)  # write token alone must not gate reads
    assert auth.bearer_auth_gate(_req(path)) is None


def test_on_mode_401_without_token(monkeypatch):
    monkeypatch.setenv("COMMANDER_REQUIRE_READ_TOKEN", "1")
    monkeypatch.setenv("COMMANDER_READ_TOKEN", TOKEN)
    c = _client()
    for path in ("/api/environment", "/api/repo/config", "/api/gh-auth-status"):
        assert c.get(path).status_code == 401, path
    assert c.get("/api/environment", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert c.get("/events").status_code == 401  # SSE, no token: rejected before streaming


def test_on_mode_accepts_bearer(monkeypatch):
    monkeypatch.setenv("COMMANDER_REQUIRE_READ_TOKEN", "1")
    monkeypatch.setenv("COMMANDER_READ_TOKEN", TOKEN)
    r = _client().get("/api/environment", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 200


def test_on_mode_health_exempt(monkeypatch):
    monkeypatch.setenv("COMMANDER_REQUIRE_READ_TOKEN", "1")
    monkeypatch.setenv("COMMANDER_READ_TOKEN", TOKEN)
    assert _client().get("/api/health").status_code not in (401, 503)


def test_on_mode_pages_and_static_stay_open(monkeypatch):
    monkeypatch.setenv("COMMANDER_REQUIRE_READ_TOKEN", "1")
    monkeypatch.setenv("COMMANDER_READ_TOKEN", TOKEN)
    assert auth.bearer_auth_gate(_req("/")) is None
    assert auth.bearer_auth_gate(_req("/static/x.js")) is None


def test_on_mode_sse_query_token(monkeypatch):
    monkeypatch.setenv("COMMANDER_REQUIRE_READ_TOKEN", "1")
    monkeypatch.setenv("COMMANDER_READ_TOKEN", TOKEN)
    for path in ("/events", "/api/sprints/s/live/stream", "/api/tickets/bulk/j/stream",
                 "/api/projects/p/environments/uat/console-stream", "/api/sprints/s/finish-stream"):
        assert auth.bearer_auth_gate(_req(path)).status_code == 401, path
        assert auth.bearer_auth_gate(_req(path, b"token=bad")).status_code == 401, path
        assert auth.bearer_auth_gate(_req(path, f"token={TOKEN}".encode())) is None, path


def test_query_token_not_accepted_on_non_sse(monkeypatch):
    monkeypatch.setenv("COMMANDER_REQUIRE_READ_TOKEN", "1")
    monkeypatch.setenv("COMMANDER_READ_TOKEN", TOKEN)
    r = auth.bearer_auth_gate(_req("/api/environment", f"token={TOKEN}".encode()))
    assert r.status_code == 401


def test_on_mode_falls_back_to_api_token(monkeypatch):
    monkeypatch.setenv("COMMANDER_REQUIRE_READ_TOKEN", "true")
    monkeypatch.setenv("COMMANDER_API_TOKEN", TOKEN)
    assert auth.bearer_auth_gate(_req("/api/environment")).status_code == 401
    assert auth.bearer_auth_gate(_req("/api/environment", headers={"Authorization": f"Bearer {TOKEN}"})) is None


def test_on_mode_without_any_token_fails_closed(monkeypatch):
    monkeypatch.setenv("COMMANDER_REQUIRE_READ_TOKEN", "1")
    assert auth.bearer_auth_gate(_req("/api/environment")).status_code == 503
    assert auth.bearer_auth_gate(_req("/api/health")) is None


def test_on_mode_localhost_exempt_unless_proxied(monkeypatch):
    monkeypatch.setenv("COMMANDER_REQUIRE_READ_TOKEN", "1")
    monkeypatch.setenv("COMMANDER_READ_TOKEN", TOKEN)
    assert auth.bearer_auth_gate(_req("/api/environment", client=("127.0.0.1", 1))) is None
    r = auth.bearer_auth_gate(_req("/api/environment", headers={"X-Forwarded-For": "1.2.3.4"}, client=("127.0.0.1", 1)))
    assert r.status_code == 401


def test_write_behaviour_unchanged(monkeypatch):
    monkeypatch.setenv("COMMANDER_API_TOKEN", TOKEN)
    assert auth.bearer_auth_gate(_req("/api/x", method="POST")).status_code == 401
    assert auth.bearer_auth_gate(_req("/api/x", method="GET")) is None


def test_injected_script_has_no_secret_and_wraps_eventsource(monkeypatch):
    monkeypatch.setenv("COMMANDER_READ_TOKEN", TOKEN)
    out = auth.inject_auth_script("<head></head>")
    assert TOKEN not in out and "EventSource" in out and "searchParams.set('token'" in out
