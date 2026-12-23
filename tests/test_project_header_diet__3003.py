"""#3003 — project header diet. Behavioural: served page parsed as DOM; Node tests."""
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402


class _Hdr(HTMLParser):
    """Collect elements inside <header id=proj-header>, tracking menu membership."""
    def __init__(self):
        super().__init__()
        self.in_hdr = False
        self.depth = 0
        self.menu_depth = None
        self.items = []  # (id, in_menu, classes)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "header" and a.get("id") == "proj-header":
            self.in_hdr = True
            self.depth = 0
        if not self.in_hdr:
            return
        if tag not in ("br", "img", "input", "meta", "link", "hr"):
            self.depth += 1
        if a.get("id") == "proj-create-menu":
            self.menu_depth = self.depth
        if a.get("id") or a.get("class"):
            self.items.append((a.get("id", ""), self.menu_depth is not None, a.get("class", "")))

    def handle_endtag(self, tag):
        if not self.in_hdr:
            return
        if self.menu_depth is not None and self.depth == self.menu_depth:
            self.menu_depth = None
        self.depth -= 1
        if tag == "header" and self.depth <= 0:
            self.in_hdr = False


_CACHE = []


def _header():
    if _CACHE:
        return _CACHE
    # No `with`: skip the app lifespan (slow startup); the page is static HTML.
    r = TestClient(server.app).get("/project/commander/sprint-mgmt")
    assert r.status_code == 200
    p = _Hdr()
    p.feed(r.text)
    _CACHE.extend(p.items)
    return _CACHE


def test_ac1_header_has_exactly_the_six_items():
    top = {i for i, in_menu, _ in _header() if not in_menu}
    # #3053: name (not a dropdown), Issues, env, Live, Resync, Bulk create
    for need in ("proj-header-issues-link", "env-chip", "proj-live",
                 "shell-resync-btn", "proj-bulk-create-btn"):
        assert need in top, need
    assert any(i == "proj-header-name" for i, _, _ in _header())
    # removed controls must not be top-level
    for gone in ("proj-mobile-switcher", "proj-create-btn", "smgmt-ar-pill-wrap",
                 "proj-header-pill", "proj-header-gh-link", "proj-header-repo"):
        assert gone not in top, gone


def test_ac2_resync_bulk_top_level_refresh_in_more_menu():
    # #3053: the ··· menu is gone; Resync and Bulk create are top-level, Refresh now is in More ▾
    top = {i for i, in_menu, _ in _header() if not in_menu}
    assert {"shell-resync-btn", "proj-bulk-create-btn"} <= top
    assert "proj-create-menu" not in {i for i, _, _ in _header()}
    from fastapi.testclient import TestClient
    page = TestClient(server.app).get("/project/commander/sprint-mgmt").text
    more = page[page.index('id="stab-group-more"'):]
    assert 'id="shell-refresh-now-btn"' in more.split("</nav>")[0]  # interval is set in Global settings only (#3004)


def test_ac3_empty_grey_pill_gone():
    assert "proj-header-pill" not in {i for i, _, _ in _header()}


def test_ac2_ac4_node_tests():
    r = subprocess.run(["node", "--test", "tests/frontend/header-diet-3003.test.mjs",
                        "tests/frontend/resync-button-2881.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
