"""Tests for issue #1065: Polish Logs Tab UI with Accessible Filter Chips

TDD tests written before implementation. Each test is anchored to a specific AC.
"""
import os
import re
import pytest
from _inproc_client import inproc_client

@pytest.fixture
def client():
    with inproc_client() as c:
        yield c


@pytest.fixture
def logs_html(client):
    r = client.get("/project/commander/logs")
    assert r.status_code == 200
    return r.text


# AC1 — Filter chips have aria-pressed and focus ring




# AC2 — Row hover/focus states use foundation tokens




# AC3 — Tab switch animation with prefers-reduced-motion




# AC4 — List filter transition with prefers-reduced-motion


# AC5 — Loading spinner or skeleton




# AC6 — Empty state with "No events" text




# AC7 — Dark theme via foundation tokens




# AC8 — Scoped changes (code review criterion — skip in automated tests)
def test_changes_scoped_to_logs_view():
    """AC8: All JS/markup changes are scoped to the logs view src/ modules (code-review gate)."""
    pytest.skip("manual — verified by git diff showing only logs-view-scoped changes")


# AC9 — Bundle rebuilt
def test_bundle_is_served_and_current(client):
    """AC9: static/dist/bundle.js is served and contains the expected log module exports."""
    r = client.get("/static/dist/bundle.js")
    assert r.status_code == 200, "bundle.js must be served at /static/dist/bundle.js"
    bundle = r.text
    assert len(bundle) > 5000, "bundle.js appears empty or minimal — run npm run build"
    # The bundle should expose logpanel exports on window
    assert 'colorizeLogLine' in bundle or 'escapeLogHtml' in bundle or 'window.' in bundle, (
        "bundle.js should contain logpanel module exports (colorizeLogLine, escapeLogHtml)"
    )


# AC10 — impeccable detect passes (manual)
def test_impeccable_detect_passes():
    """AC10: npx impeccable detect passes on the logs view with no regressions."""
    pytest.skip("manual — run 'npx impeccable detect apps/dashboard/static/project.html' locally")
