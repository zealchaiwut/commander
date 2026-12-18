"""Tests for issue #732: Dead ?tab=status deep-link after Status moved into Analytics.

Follow-up to #715, which removed the standalone `pane-status` element and relocated
Status into the Analytics tab as the `anl-panel-status` sub-tab. The regression: a
legacy `?tab=status` deep-link still mapped to the `status` tab and toggled a
now-nonexistent `pane-status`, activating nothing visible (blank content) instead of
opening Analytics -> Status.

The fix lives entirely in the SPA routing logic inside the static file
`apps/dashboard/static/project.html` (parseUrl / switchTab). That logic is plain
client-side JS with no HTTP surface, so the routing acceptance criteria are verified
by introspecting the shipped source. One HTTP smoke test confirms the UAT server
actually serves the deep-link target page.
"""
import os
import pathlib
import re

from _inproc_client import inproc_client
import pytest


REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
PROJECT_HTML = REPO_ROOT / "apps" / "dashboard" / "static" / "project.html"


@pytest.fixture(scope="module")
def html():
    assert PROJECT_HTML.exists(), f"missing {PROJECT_HTML}"
    return PROJECT_HTML.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def switch_tab_body(html):
    start = html.index("function switchTab(")
    end = html.index("function toggleStabDropdown(", start)
    return html[start:end]


@pytest.fixture(scope="module")
def parse_url_body(html):
    start = html.index("function parseUrl(")
    end = html.index("\n}", start) + 2
    return html[start:end]


@pytest.fixture
def client():
    with inproc_client() as c:
        yield c


# --- Acceptance Criteria ---





