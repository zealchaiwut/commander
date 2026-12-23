"""Issue #2493: project header + Plan/Run/History/More tabs. TestClient only."""
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))

import server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

client = TestClient(server.app, raise_server_exceptions=False)


def _page():
    r = client.get("/project/commander/sprint-mgmt")
    assert r.status_code == 200
    return r.text


def test_header_and_tab_refs_served():
    html = _page()
    assert html.count('data-ref="project.header"') == 1
    for ref in ("project.header.title", "project.header.issues", "project.header.live",
                "project.header.resync", "project.header.bulk-create",
                "project.tab.plan", "project.tab.run", "project.tab.history", "project.tab.more"):
        assert f'data-ref="{ref}"' in html, ref


def test_tab_order_and_no_failures_tab():
    html = _page()
    nav = html[html.index('id="sub-tabs"'):html.index("</nav>", html.index('id="sub-tabs"'))]
    order = [nav.index(f'data-ref="project.tab.{t}"') for t in ("plan", "run", "history", "more")]
    assert order == sorted(order)
    assert not re.search(r"Failures|stab-failures|pane-failures", nav)
    # Issues is a header link since #3053/#2908; More holds Refresh now, Deploy, Settings
    for item in ("Refresh now", "Deploy", "Settings"):
        assert item in nav


def test_legacy_failures_page_redirects_to_history_failed():
    r = client.get("/project/commander/failures", follow_redirects=False)
    assert r.status_code in (301, 302)
    loc = r.headers["location"]
    assert "view=history" in loc and "filter=failed" in loc


def test_api_failures_still_json():
    r = client.get("/api/failures")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/json")
    assert isinstance(r.json(), list)
