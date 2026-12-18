"""Issue #2276 — orphaned rerun-modal CSS removed from project.html (served page)."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = REPO_ROOT / "apps" / "dashboard"
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(DASHBOARD_DIR))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")
os.environ.setdefault("COMMANDER_DISABLE_NEON", "1")

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402


@pytest.fixture(scope="module")
def page():
    r = TestClient(server.app, raise_server_exceptions=False).get("/project/commander/sprint-mgmt")
    assert r.status_code == 200
    return r.text


def _css_selectors(html: str) -> str:
    return "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S))


@pytest.mark.parametrize("cls", [
    "hist-head-btn--rerun", "hist-head-btn--rerun-primary",
    "smgmt-run-btn--rerun", "rr-uat-warning",
])
def test_orphaned_rules_gone_from_served_css(page, cls):
    assert not re.search(r"\." + re.escape(cls) + r"(?![\w-])", _css_selectors(page))


@pytest.mark.parametrize("cls", [
    "rr-ticket-list", "rr-ticket-row", "rr-controls", "rr-cat-summary", "rr-cat-uat",
])
def test_rules_still_used_by_live_modals_retained(page, cls):
    assert re.search(r"\." + re.escape(cls) + r"(?![\w-])", _css_selectors(page))


def test_no_dom_or_js_user_of_removed_classes():
    removed = re.compile(r"hist-head-btn--rerun|smgmt-run-btn--rerun|rr-uat-warning")
    for p in (DASHBOARD_DIR / "static" / "src").rglob("*.js"):
        assert not removed.search(p.read_text()), p
