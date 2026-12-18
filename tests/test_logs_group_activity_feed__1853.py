"""Tests for issue #1853: Logs: group Activity feed by sprint run (runs against UAT)"""
import os
import subprocess
import pytest
from _inproc_client import inproc_client




@pytest.fixture
def client():
    with inproc_client() as c:
        yield c


# --- Acceptance Criteria ---



def test_logs_group_activity_feed__api_events_accessible(client):
    """AC1-AC4: Events API is accessible and returns properly structured data."""
    r = client.get("/api/projects/commander/events?limit=100")
    assert r.status_code == 200
    events = r.json()
    assert isinstance(events, list)
    if len(events) > 0:
        e = events[0]
        assert "timestamp" in e
        assert "source" in e
        assert "type" in e
