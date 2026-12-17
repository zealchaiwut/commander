"""Issue #2953 — fail closed on PRD without API token; mask env secrets; gate log routes.

TestClient in-process; no live HTTP.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))

from fastapi.testclient import TestClient  # noqa: E402

import server as srv  # noqa: E402
from routers import settings_service  # noqa: E402

REMOTE = ("203.0.113.9", 5000)
LOOP = ("127.0.0.1", 5000)


def _client(host=REMOTE):
    return TestClient(srv.app, raise_server_exceptions=False, client=host)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in ("COMMANDER_REQUIRE_READ_TOKEN", "COMMANDER_READ_TOKEN",
              "COMMANDER_API_TOKEN", "COMMANDER_REQUIRE_TOKEN", "ENVIRONMENT"):
        monkeypatch.delenv(k, raising=False)


def test_ac1_prd_without_token_writes_503(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "prd")
    r = _client().post("/api/sprints/x/dispatch", json={"all": True})
    assert r.status_code == 503
    assert "COMMANDER_API_TOKEN" in r.json()["detail"]


def test_ac1_require_token_flag_writes_503(monkeypatch):
    monkeypatch.setenv("COMMANDER_REQUIRE_TOKEN", "1")
    assert _client().post("/api/sprints/x/dispatch", json={}).status_code == 503


def test_ac1_prd_with_token_reaches_handler(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "prd")
    monkeypatch.setenv("COMMANDER_API_TOKEN", "tok")
    r = _client().post("/api/sprints/x/dispatch", json={"all": True},
                       headers={"Authorization": "Bearer tok"})
    assert r.status_code != 503 and r.status_code not in (401, 403)


def test_ac1_uat_dev_unchanged(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "uat")
    r = _client().post("/api/sprints/x/dispatch", json={})
    assert r.status_code not in (503, 401, 403)


def test_ac1_health_reports_misconfigured(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "prd")
    r = _client(LOOP).get("/api/health")
    assert r.json()["auth"] == "misconfigured"
    monkeypatch.setenv("COMMANDER_API_TOKEN", "tok")
    assert _client(LOOP).get("/api/health").json()["auth"] == "ok"


def test_ac2_loopback_allowed_without_token(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "prd")
    r = _client(LOOP).post("/api/sprints/x/dispatch", json={})
    assert r.status_code != 503


def test_ac2_loopback_with_forwarding_header_blocked(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "prd")
    r = _client(LOOP).post("/api/sprints/x/dispatch", json={},
                           headers={"X-Forwarded-For": "198.51.100.1"})
    assert r.status_code == 503


def test_ac3_env_vars_get_masks_secrets(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text(
        "GH_TOKEN=ghp_supersecret\nCOMMANDER_API_TOKEN=apitok123\n"
        "DB_PASSWORD=pw\nEMPTY_KEY=\nPLAIN=visible\n")
    monkeypatch.setattr(settings_service, "_resolve_project_slug", lambda s: "o/r")
    monkeypatch.setattr(settings_service, "_env_working_dir", lambda s, r, e: str(tmp_path))
    r = _client(LOOP).get("/api/projects/r/environments/prd/env-vars")
    assert r.status_code == 200
    body = r.text
    for secret in ("ghp_supersecret", "apitok123", "pw\""):
        assert secret not in body
    by_key = {v["key"]: v for v in r.json()["vars"]}
    assert by_key["GH_TOKEN"]["status"] == "set" and by_key["GH_TOKEN"]["value"] == ""
    assert by_key["COMMANDER_API_TOKEN"]["status"] == "set"
    assert by_key["EMPTY_KEY"]["status"] == "unset"
    assert by_key["PLAIN"]["value"] == "visible"


@pytest.mark.parametrize("path", ["/logs/tail", "/runs/s/1/coder/log", "/runs/s/1/coder/log/tail"])
def test_ac4_log_routes_gated(monkeypatch, path):
    monkeypatch.setenv("COMMANDER_REQUIRE_READ_TOKEN", "1")
    monkeypatch.setenv("COMMANDER_READ_TOKEN", "rt")
    c = _client()
    assert c.get(path).status_code == 401
    assert c.get(path, headers={"Authorization": "Bearer rt"}).status_code != 401


def test_ac4_log_routes_open_when_gate_off():
    assert _client().get("/logs/tail").status_code != 401
