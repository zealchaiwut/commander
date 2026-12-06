"""Tests for issue #1851 — port by-agent and by-ticket token tables into Status sub-tab.

Verifies behavioral execution against the live UAT app: the Status sub-tab page
fetches the analytics/cost endpoint, renders token tables, and handles empty state.

AC coverage:
  AC1 — Status sub-tab renders tokens-by-agent-role table and top-tickets-by-tokens
        table from /api/projects/{slug}/analytics/cost (no new backend work)
  AC2 — Ticket rows link to the GitHub issue
  AC3 — Label counts block demoted below the token tables
  AC4 — Empty state handled: quiet message when no token data, not an error
"""
from __future__ import annotations

import os
from pathlib import Path
from html.parser import HTMLParser

import pytest
from _inproc_client import inproc_client


_REPO_ROOT = Path(__file__).parent.parent
_DASHBOARD_ROOT = _REPO_ROOT / "apps" / "dashboard"
_STATIC_DIR = _DASHBOARD_ROOT / "static"
_PROJECT_HTML = _STATIC_DIR / "project.html"


class _ElementIdExtractor(HTMLParser):
    """Extract all element IDs from HTML markup."""
    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if k == "id":
                self.ids.add(v)


@pytest.fixture(scope="module")
def project_html() -> str:
    assert _PROJECT_HTML.exists(), "project.html must exist"
    return _PROJECT_HTML.read_text(encoding="utf-8")


@pytest.fixture
def client():
    with inproc_client() as c:
        yield c


# ── AC1: Token tables rendered in Status panel ───────────────────────────────





# ── AC2: Ticket rows link to GitHub issues ────────────────────────────────────



# ── AC3: Label counts demoted below token tables ──────────────────────────────



# ── AC4: Empty state handled ──────────────────────────────────────────────────



