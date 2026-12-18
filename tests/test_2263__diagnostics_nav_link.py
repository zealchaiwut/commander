"""Tests for issue #2263: Make diagnostics.html reachable from the current shell.

AC1 — A nav entry to /diagnostics exists in the current shell (home or project header).
AC2 — The page loads and its checks run.

Tests read the static HTML files directly (no running server required for AC1)
and use TestClient for AC2 to exercise the actual route.
"""
from __future__ import annotations

import pytest

from shell_sidebar_render import sidebar_links

# Since #2492 the nav lives in the shared sidebar shell (static/shell-sidebar.js),
# which home and project pages both load; the old top-nav markup is gone.


def _diag_link(path):
    return next((l for l in sidebar_links(path=path) if l["href"] == "/diagnostics"), None)


# ── AC1: nav entry to /diagnostics on the home page ───────────────────────────

def test_ac1_home_sidebar_has_diagnostics_link():
    link = _diag_link("/")
    assert link is not None, "the sidebar on / must link to /diagnostics"
    assert link["ref"] == "shell.sidebar.diagnostics"


# ── AC1: nav entry to /diagnostics on a project page ─────────────────────────

def test_ac1_project_sidebar_has_diagnostics_link():
    link = _diag_link("/project/commander/sprint-mgmt")
    assert link is not None, "the sidebar on a project page must link to /diagnostics"
    assert link["active"] is False


def test_ac1_diagnostics_link_active_on_diagnostics_page():
    assert _diag_link("/diagnostics")["active"] is True


# ── AC2: /diagnostics route returns 200 with check content ───────────────────

@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    from server import app
    yield TestClient(app)


def test_ac2_diagnostics_page_returns_200(client):
    """GET /diagnostics must return 200 OK."""
    r = client.get("/diagnostics")
    assert r.status_code == 200, f"Expected 200, got {r.status_code}"


def test_ac2_diagnostics_page_contains_checks_markup(client):
    """GET /diagnostics response body must contain the health checks container."""
    r = client.get("/diagnostics")
    assert r.status_code == 200
    assert "checks-list" in r.text, (
        "/diagnostics page must include the checks-list element"
    )
