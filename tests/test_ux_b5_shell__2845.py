"""Issue #2845 — styled 404 (HTML for browsers, JSON for API) and local icon font."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
for p in (str(ROOT), str(ROOT / "apps" / "dashboard")):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient  # noqa: E402

import server as srv  # noqa: E402

STATIC = ROOT / "apps" / "dashboard" / "static"


def test_ux_b5_shell__404_html_for_browsers_with_link_home():
    c = TestClient(srv.app)
    r = c.get("/nope", headers={"accept": "text/html,application/xhtml+xml"})
    assert r.status_code == 404
    assert "text/html" in r.headers["content-type"]
    assert re.search(r'<a[^>]+href="/"', r.text)


def test_ux_b5_shell__404_keeps_json_for_api_paths():
    c = TestClient(srv.app)
    r = c.get("/api/definitely-not-a-route", headers={"accept": "text/html"})
    assert r.status_code == 404
    assert r.json() == {"detail": "Not Found"}
    r2 = c.get("/nope", headers={"accept": "application/json"})
    assert r2.status_code == 404 and r2.json() == {"detail": "Not Found"}


def test_ux_b5_shell__icon_stylesheet_is_local_and_served():
    c = TestClient(srv.app)
    for page in ("project.html", "home.html", "report.html", "diagnostics.html", "home-preview.html"):
        html = (STATIC / page).read_text()
        hrefs = re.findall(r'<link[^>]+rel="stylesheet"[^>]+href="([^"]+)"', html)
        assert not [h for h in hrefs if "cdn.jsdelivr.net" in h], page
        assert any("tabler" in h for h in hrefs), page
    css = c.get("/static/vendor/tabler/tabler-icons.min.css")
    assert css.status_code == 200 and "cdn.jsdelivr" not in css.text
    assert c.get("/static/vendor/tabler/fonts/tabler-icons.woff2").status_code == 200
