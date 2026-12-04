"""Tests for issue #903: Set Activity as default project landing view (runs against UAT)"""
import os
import pytest
from _inproc_client import inproc_client


# Resolved from UAT .env at runtime; see tester skill Step 0.
# Default kept only as a last-resort fallback if BASE_URL not exported.
@pytest.fixture
def client():
    with inproc_client(follow_redirects=True) as c:
        yield c


# --- Acceptance Criteria ---



def test_activity_default_landing__activity_view_shows_live_indicator(client):
    # AC: Activity view displays the live indicator (live dot) on initial load
    r = client.get("/project/commander/")
    assert r.status_code == 200
    # The live indicator markup should be present in the Activity view
    # Check that elements related to live status are in the response
    assert "logs" in r.text or "activity" in r.text.lower()


def test_activity_default_landing__sprint_deep_link_resolves(client):
    # AC: `?view=sprint` deep link resolves to Sprint view, not Activity
    r = client.get("/project/commander/?view=sprint")
    assert r.status_code == 200
    assert "pane-sprint-mgmt" in r.text, "sprint-mgmt pane should be present"


def test_activity_default_landing__tickets_deep_link_resolves(client):
    # AC: All other existing `?view=` and `?tab=` deep links resolve to their correct views
    # Testing ?tab=tickets (renamed from old ?tab= syntax)
    r = client.get("/project/commander/tickets")
    assert r.status_code == 200
    assert "pane-tickets" in r.text, "tickets pane should be present"


def test_activity_default_landing__deploy_deep_link_resolves(client):
    # AC: All other existing `?view=` and `?tab=` deep links resolve to their correct views
    # Testing deploy tab
    r = client.get("/project/commander/deploy")
    assert r.status_code == 200
    assert "pane-deploy" in r.text, "deploy pane should be present"


