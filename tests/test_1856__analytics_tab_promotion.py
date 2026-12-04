"""Tests for issue #1856: Analytics promoted to top-level tab, lands on Metrics sub-tab.

TDD tests written before implementation.
Each test is anchored to a specific acceptance criterion.

Run with:
    pytest tests/test_1856__analytics_tab_promotion.py -v
"""
from __future__ import annotations

import os
import pathlib
import subprocess

from _inproc_client import inproc_client
import pytest

# ── Paths ──────────────────────────────────────────────────────────────────────
_REPO_ROOT = pathlib.Path(__file__).parent.parent
_STATIC_DIR = _REPO_ROOT / "apps" / "dashboard" / "static"
_PROJECT_HTML = _STATIC_DIR / "project.html"
_TABS_JS = _STATIC_DIR / "src" / "shell" / "tabs.js"

@pytest.fixture
def client():
    with inproc_client(follow_redirects=True) as c:
        yield c


@pytest.fixture(scope="module")
def project_html() -> str:
    return _PROJECT_HTML.read_text()


@pytest.fixture(scope="module")
def tabs_js() -> str:
    return _TABS_JS.read_text()


# ── AC1: Opening Analytics lands on the Metrics sub-tab ──────────────────────







# ── AC2: Analytics is a top-level tab ────────────────────────────────────────



def test_ac2_stab_metrics_not_inside_manage_dropdown(project_html):
    """AC2: stab-metrics is NOT a descendant of the Manage dropdown (#stab-group-manage)."""
    manage_group_start = project_html.find('id="stab-group-manage"')
    assert manage_group_start != -1, "stab-group-manage not found"

    # Find the end of the manage group div
    # Count nested divs to find the matching closing tag
    depth = 0
    i = manage_group_start
    while i < len(project_html):
        if project_html[i:i+4] == "<div":
            depth += 1
        elif project_html[i:i+6] == "</div>":
            depth -= 1
            if depth == 0:
                manage_group_end = i + 6
                break
        i += 1
    else:
        pytest.fail("Could not find end of stab-group-manage div")

    manage_group_html = project_html[manage_group_start:manage_group_end]
    assert 'id="stab-metrics"' not in manage_group_html, (
        "stab-metrics must NOT be inside #stab-group-manage — "
        "Analytics is promoted to a top-level tab (issue #1856)"
    )




# ── AC3: Calibration still reachable as a sub-tab ────────────────────────────



# ── AC4: Deep links that referenced the old path still resolve ────────────────



