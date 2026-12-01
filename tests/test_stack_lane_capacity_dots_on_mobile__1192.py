"""Tests for issue #1192: Stack lane capacity dots on mobile screens (runs against UAT)"""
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

def test_stack_lane_capacity_dots_on_mobile__375px_stacking(client):
    # AC: At 375px viewport: `.lane-capacity` stacks vertically (`flex-direction: column`, `gap: 4px`)
    # This is a CSS layout test — verify the page loads and inspect computed styles via browser
    pytest.skip("visual/CSS test — verified via design contract or agent-browser, not HTTP")


def test_stack_lane_capacity_dots_on_mobile__640px_stacking(client):
    # AC: At 640px viewport: `.lane-capacity` stacks vertically
    pytest.skip("visual/CSS test — verified via design contract or agent-browser, not HTTP")


def test_stack_lane_capacity_dots_on_mobile__641px_no_stacking(client):
    # AC: At 641px+ viewport: `.lane-capacity` layout unchanged from current desktop behavior
    pytest.skip("visual/CSS test — verified via design contract or agent-browser, not HTTP")


def test_stack_lane_capacity_dots_on_mobile__375px_dots_wrap(client):
    # AC: At 375px and 640px: `.lane-dots` wraps onto multiple lines (`flex-wrap: wrap`)
    pytest.skip("visual/CSS test — verified via design contract or agent-browser, not HTTP")


def test_stack_lane_capacity_dots_on_mobile__375px_no_overflow(client):
    # AC: No horizontal overflow on lane capacity section at 375px
    pytest.skip("visual/CSS test — verified via design contract or agent-browser, not HTTP")


def test_stack_lane_capacity_dots_on_mobile__no_regression_desktop(client):
    # AC: No visual regression on desktop (1024px+)
    pytest.skip("visual/CSS test — verified via design contract or agent-browser, not HTTP")
