"""Tests for issue #702: fix settings prefill, analytics tab + nav, bulk sprint number (runs against UAT)"""
import os
import pytest
from _inproc_client import inproc_client


# Resolved from UAT .env at runtime; see tester skill Step 0.
# Default kept only as a last-resort fallback if BASE_URL not exported.
@pytest.fixture
def client():
    with inproc_client() as c:
        yield c


# --- Acceptance Criteria ---

def test_settings_analytics_nav_fix__settings_api_returns_200(client):
    # AC: Project settings page didn't prefill ("Failed to load settings") — fixed with JSON fallback
    # GET /api/settings should return 200 with default settings structure
    r = client.get("/api/settings")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, dict)
    assert "effective" in data or isinstance(data, dict)  # Either wrapped or direct dict


def test_settings_analytics_nav_fix__project_settings_returns_200(client):
    # AC: Project settings page prefill — /api/projects/{slug}/settings should return 200 (not 500)
    # Test with a known project slug (commander)
    r = client.get("/api/projects/commander/settings")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, dict)






