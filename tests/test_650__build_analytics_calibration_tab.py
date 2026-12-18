"""Tests for issue #650 — Build Analytics page with Calibration tab.

Acceptance criteria tested:
  AC1  — Analytics page reachable from project view via "Analytics" nav entry
  AC2  — Header with project name + scope selector that updates ANL-1 query params
  AC3  — Tab bar: "Calibration" active by default, "Metrics" tab present
  AC4  — Scatter plot renders as SVG
  AC5  — Scatter dots colored by size: S=green, M=blue, L=amber, XL=red
  AC6  — Reference gridlines and tick labels at 5/15/30/60/90 min on both axes
  AC7  — Dashed diagonal line (est = actual) across scatter plot
  AC8  — Gridline/axis colors use CSS variables (themes correctly in dark mode)
  AC9  — Calibration table: size, configured, count, min, avg, max, verdict columns
  AC10 — Verdict: "over", "under", or "on-target" by comparing avg vs configured
  AC11 — Each applicable table row has an "apply Xm" action button
  AC12 — "apply Xm" calls PUT /api/projects/{slug}/settings with avg as override
  AC13 — After applying, page re-fetches to reflect new configured value
  AC14 — Scope selector change re-queries ANL-1 and updates scatter + table
  AC15 — Design tokens from mock (--bg, --surface, etc.) used throughout
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch


_REPO_ROOT = Path(__file__).parent.parent
_DASHBOARD_ROOT = _REPO_ROOT / "apps" / "dashboard"
_SM_ROOT = _REPO_ROOT / "services" / "sprint_manager"
_STATIC_DIR = _DASHBOARD_ROOT / "static"
_ANALYTICS_HTML = _STATIC_DIR / "analytics.html"
_PROJECT_HTML = _STATIC_DIR / "project.html"

for _p in (str(_DASHBOARD_ROOT), str(_SM_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


# ---------------------------------------------------------------------------
# AC1: Analytics nav entry in project.html
# ---------------------------------------------------------------------------

class TestCalibrationNavEntry:
    """AC1: Analytics page reachable from project view via 'Analytics' nav entry."""

    def test_project_html_has_analytics_nav_group(self):
        assert _PROJECT_HTML.exists(), "project.html must exist"
        html = _PROJECT_HTML.read_text(encoding="utf-8")
        assert "analytics" in html.lower(), \
            "project.html must have an Analytics nav entry"

    def test_analytics_nav_links_to_analytics_page(self):
        html = _PROJECT_HTML.read_text(encoding="utf-8")
        assert "stab-analytics-page" in html or "/analytics" in html, \
            "project.html nav must contain a link to the analytics page"

    def test_analytics_route_redirects_to_failures(self):
        """The standalone analytics page was retired: route 301-redirects to Failures."""
        from server import app
        from starlette.testclient import TestClient

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/project/commander/analytics", follow_redirects=False)
        assert resp.status_code == 301
        assert resp.headers["location"] == "/project/commander/sprint-mgmt?view=history&filter=failed"



# ---------------------------------------------------------------------------
# AC2-AC3: Page header, scope selector, tab bar
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC4-AC8: Scatter plot
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC9-AC11: Calibration table
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC12-AC13: Apply calibration writes settings
# ---------------------------------------------------------------------------

class TestApplyCalibration:
    """AC12-AC13: apply button calls PUT /api/projects/{slug}/settings."""





    def test_put_settings_endpoint_accepts_estimation_s_minutes(self):
        """AC13: PUT /api/projects/{slug}/settings with estimation_s_minutes returns 200."""
        from server import app
        from starlette.testclient import TestClient

        with (
            patch("server._resolve_project_slug", return_value="test/repo"),
            patch("server._settings_repo") as mock_repo,
        ):
            mock_repo.get_setting_scoped.return_value = {}
            mock_repo.get_setting.return_value = {}
            mock_repo.set_setting.return_value = None
            client = TestClient(app)
            resp = client.put(
                "/api/projects/commander/settings",
                json={"estimation_s_minutes": 4},
            )
        assert resp.status_code == 200, \
            f"PUT /api/projects/slug/settings must return 200, got {resp.status_code}"
        data = resp.json()
        assert "estimation_s_minutes" in data, \
            "Response must include updated estimation_s_minutes field"

    def test_put_settings_returns_updated_configured_value(self):
        """AC13: Page reload reflects new configured value via GET calibration endpoint."""
        from server import app
        from starlette.testclient import TestClient

        with (
            patch("server._resolve_project_slug", return_value="test/repo"),
            patch("server._settings_repo") as mock_repo,
        ):
            # Simulate stored setting after apply
            mock_repo.get_setting.return_value = {"estimation_s_minutes": 4}
            client = TestClient(app)
            resp = client.get("/api/projects/commander/settings")
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("estimation_s_minutes") == 4, \
            "GET settings must return the applied value after PUT"


# ---------------------------------------------------------------------------
# AC14: Scope selector re-queries calibration
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# AC15: Design tokens
# ---------------------------------------------------------------------------

