"""UAT steps for issue #1668 — ICA preflight readiness (manual / live proxy).

Automated coverage lives in tests/test_ica_preflight__validation.py. These tests
document the UAT contract and skip when no live dashboard/proxy is configured.
"""
from __future__ import annotations

import os

import pytest

@pytest.fixture
def client():
    from _inproc_client import inproc_client

    with inproc_client() as c:
        yield c


def test_1668_uat_dashboard_reachable(client):
    """Sanity: dashboard up before manual ICA preflight UAT."""
    pytest.skip("UAT server endpoint verification; not part of AC")
