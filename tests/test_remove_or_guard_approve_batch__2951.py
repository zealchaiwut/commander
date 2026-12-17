"""Tests for #2951: approve-batch removed; no-preflight content types rejected."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("COMMANDER_API_TOKEN", raising=False)
    return TestClient(server.app)


def _boom(*a, **k):
    raise AssertionError("GitHub close must not be called")


@pytest.mark.parametrize("qs", ["", "?dry_run=true"])
def test_ac1_approve_batch_gone_and_closes_nothing(client, monkeypatch, qs):
    monkeypatch.setattr(server.github_client, "approve_issue", _boom)
    monkeypatch.setattr(
        server.github_client, "list_open_uat_issues",
        lambda repo_name=None: [{"number": 1, "title": "x"}],
    )
    r = client.post(f"/api/projects/owner/repo/approve-batch{qs}")
    assert r.status_code in (404, 405)
    r = client.post("/api/projects/owner/repo/approve-batch",
                    json={"confirm": True})
    assert r.status_code in (404, 405)


@pytest.mark.parametrize("path", [
    "/api/sprints/sprint-10/uat-signoff?project=owner/repo",
    "/api/sprints/sprint-10/finish",
    "/api/sprints/sprint-10/finish-bg",
    "/api/sprints/sprint-10/dispatch",
])
@pytest.mark.parametrize("ctype", [
    "text/plain", "application/x-www-form-urlencoded",
    "multipart/form-data; boundary=x", "TEXT/PLAIN; charset=utf-8",
])
def test_ac3_simple_content_types_rejected(client, monkeypatch, path, ctype):
    monkeypatch.setattr(server.github_client, "approve_issue", _boom)
    r = client.post(path, content=b"{}", headers={"Content-Type": ctype})
    assert r.status_code == 415


def test_ac3_json_not_rejected_by_gate(client, monkeypatch):
    monkeypatch.setattr(server.github_client, "approve_issue", _boom)
    r = client.post(
        "/api/sprints/sprint-10/uat-signoff?project=owner/repo&dry_run=true",
        json={},
    )
    assert r.status_code != 415


def test_ac2_no_remaining_caller_hits_approve_batch(client):
    """Route table has no approve-batch route."""
    paths = [getattr(r, "path", "") for r in server.app.routes]
    assert not any("approve-batch" in p for p in paths)
