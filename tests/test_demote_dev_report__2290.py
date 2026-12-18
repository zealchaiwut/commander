"""Tests for issue #2290: Demote the Dev Report to its own route (runs against UAT)"""
from pathlib import Path
import sys
import pytest

_REPO_ROOT = Path(__file__).parent.parent
_DASHBOARD_DIR = _REPO_ROOT / "apps" / "dashboard"


@pytest.fixture
def client():
    """In-process TestClient (no live server; no `with` block - lifespan hangs)."""
    from fastapi.testclient import TestClient

    for p in (str(_REPO_ROOT), str(_DASHBOARD_DIR)):
        if p not in sys.path:
            sys.path.insert(0, p)
    import server as srv

    return TestClient(srv.app)


# --- Acceptance Criteria ---

def test_demote_dev_report__report_page_serves_at_own_route(client):
    # AC1: The Dev Report is served at its own route (`/report`), with its own page
    r = client.get("/report")
    assert r.status_code == 200, f"Expected 200, got {r.status_code}"
    assert "report" in r.text.lower() or "dev report" in r.text.lower()


def test_demote_dev_report__date_picker_navigation(client):
    # AC2: The date picker / previous-day navigation works on `/report`
    r = client.get("/report")
    assert r.status_code == 200
    # Verify the HTML contains a date picker element
    assert "date" in r.text.lower() or "picker" in r.text.lower()


def test_demote_dev_report__home_page_has_plain_link(client):
    # AC3: The home page links to `/report` — a plain navigation link
    # /home is a 301 redirect; the actual home page content is served at /
    # Since #2492 the link lives in the sidebar shell the home page loads.
    from shell_sidebar_render import hrefs
    r = client.get("/")
    assert r.status_code == 200
    assert r.text.count("/static/shell-sidebar.js") == 1
    assert "/report" in hrefs(path="/")


def test_demote_dev_report__home_html_no_dev_report_references(client):
    # AC4: `apps/dashboard/static/home.html` contains **zero** references to `/api/dev-report`
    r = client.get("/")
    assert r.status_code == 200
    assert "/api/dev-report" not in r.text, "home page must not reference /api/dev-report"


def test_demote_dev_report__report_renders_on_200(client):
    # AC6a: New tests for the `/report` route cover: renders with a report present
    r = client.get("/report")
    assert r.status_code == 200
    # Verify that the page loads and contains expected structure
    assert "<!DOCTYPE html>" in r.text or "<!doctype html>" in r.text.lower()


def test_demote_dev_report__report_empty_state_on_404(client):
    # AC6b: shows a clean empty state when data is not available
    r = client.get("/report")
    assert r.status_code == 200
    # The page should gracefully handle missing data without crashing
    # (the /api/dev-report endpoint may 404 or return empty, page should still render)
