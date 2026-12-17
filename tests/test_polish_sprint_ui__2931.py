"""Issue #2931 — behavioural checks run via node (fake DOM) + served HTML parse."""
import subprocess
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_node_behaviour_suite():
    r = subprocess.run(["node", "--test", "tests/frontend/polish-sprint-ui-2931.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


class _P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.attrs = []
    def handle_starttag(self, tag, attrs):
        self.attrs.append((tag, dict(attrs)))


def test_served_header_more_menu_contents():
    from fastapi.testclient import TestClient
    import sys
    sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
    import server
    c = TestClient(server.app)
    html = c.get("/static/project.html").text
    p = _P(); p.feed(html)
    by_ref = {a.get("data-ref"): (t, a) for t, a in p.attrs if a.get("data-ref")}
    assert "project.tab.more" in by_ref
    assert by_ref["project.tab.more"][1].get("aria-haspopup") == "true"
    assert by_ref["project.tab.more.deploy"][1].get("role") == "menuitem"
    assert by_ref["project.tab.more.settings"][1].get("role") == "menuitem"
    # Deploy/Settings are not top-level tabs: the only role=tab with those ids absent
    top = [a.get("id") for t, a in p.attrs if a.get("role") == "tab"]
    assert "stab-deploy" not in top and "stab-settings" not in top
    # desktop override that flattened the menu is gone
    assert "#stab-group-more > .stab-trigger { display: none; }" not in html
