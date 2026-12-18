"""UAT HTTP tests for issue #1860 — changelog index endpoint.

These tests verify the changelog endpoint works against the UAT environment.
They exercise the actual HTTP API and real filesystem data.
"""
import os
import pytest
from _inproc_client import inproc_client



@pytest.fixture
def client():
    with inproc_client() as c:
        yield c


class TestChangelogHTTPUAT:
    """UAT-level HTTP tests for the changelog endpoint."""





    def test_limit_parameter_works(self, client):
        """limit=5 caps result to 5 entries."""
        r = client.get("/api/projects/commander/changelog?env=uat&limit=5")
        data = r.json()
        assert len(data) <= 5, f"limit=5 should return at most 5 entries, got {len(data)}"




    def test_zero_gh_api_calls(self, client, call_budget_fixture):
        """Endpoint makes zero GitHub API calls (filesystem only)."""
        client.get("/api/projects/commander/changelog?env=uat&limit=5")
        call_budget_fixture.assert_zero_gh()
