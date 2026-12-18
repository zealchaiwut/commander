from html.parser import HTMLParser
from fastapi.testclient import TestClient


class _P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.order = []
        self._in_script = False
        self._attrs = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("rel") == "stylesheet":
            self.order.append("stylesheet")
        elif tag == "script":
            self._in_script = True
            self._attrs = a
            if a.get("src") or a.get("type") == "module":
                self.order.append("script-ext")
        elif tag == "style":
            self.order.append("stylesheet")

    def handle_data(self, data):
        if self._in_script and not self._attrs.get("src") and "data-theme" in data:
            self.order.append("theme-bootstrap")

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_script = False


def test_honour_view_first_paint__theme_bootstrap_before_styles_and_scripts():
    import server as srv
    client = TestClient(srv.app)
    r = client.get("/project/x?view=run")
    assert r.status_code == 200
    head = r.text.split("</head>")[0]
    p = _P()
    p.feed(head)
    assert "theme-bootstrap" in p.order
    first = p.order.index("theme-bootstrap")
    assert first == 0, p.order
