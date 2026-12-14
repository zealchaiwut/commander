"""Issue #2908: header tab row. Parses the served project page via TestClient."""
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))


class _Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.by_id = {}
        self.stack = []  # ancestor id chain

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.stack.append((tag, a.get("id")))
        if a.get("id"):
            self.by_id[a["id"]] = {"tag": tag, "attrs": a, "ancestors": [i for _, i in self.stack[:-1] if i]}

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


@pytest.fixture(scope="module")
def page():
    import server  # noqa: F401
    from fastapi.testclient import TestClient

    r = TestClient(server.app, raise_server_exceptions=False).get("/project/commander/sprint-mgmt")
    assert r.status_code == 200
    p = _Collect()
    p.feed(r.text)
    return r.text, p.by_id


def test_ac_tab_row_plan_run_history_with_new_sprint_on_same_row(page):
    _, ids = page
    nav = ids["stab-plan"]["ancestors"]
    for t in ("stab-run", "stab-history"):
        assert ids[t]["ancestors"] == nav
    # New sprint button lives in the actions container, a sibling of the tab nav
    assert "smgmt-new-sprint-btn" in ids
    assert "stab-plan" not in ids["smgmt-new-sprint-btn"]["ancestors"]
    # old toolbar row removed
    assert "smgmt-subtab-board" not in ids


def test_ac_issues_tab_removed_and_link_added(page):
    html, ids = page
    assert "stab-tickets" not in ids
    link = ids["proj-header-issues-link"]
    assert link["tag"] == "a"
    assert link["attrs"]["target"] == "_blank"
    assert "noopener" in link["attrs"]["rel"]


def test_ac_deploy_and_settings_under_more(page):
    _, ids = page
    for t in ("stab-deploy", "stab-settings"):
        assert "stab-group-more" in ids[t]["ancestors"]


def test_ac_health_strip_only_in_history_view(page):
    _, ids = page
    assert "smgmt-subview-history" in ids["sprint-health-strip"]["ancestors"]


def test_ac_refresh_default_on_30s(page):
    html, ids = page
    # the served pill label defaults to 30s and the red off state is gone
    m = re.search(r'id="smgmt-ar-pill-label">([^<]*)<', html)
    assert m and m.group(1) == "30s"
    off = re.search(r"\.smgmt-ar-pill\.is-off\s*\{([^}]*)\}", html)
    assert off and "red" not in off.group(1)
