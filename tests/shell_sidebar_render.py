"""Run the real shell sidebar renderer (static/shell-sidebar.js) under Node (#2492).

Shared by tests that need to know which links the sidebar shell renders.
Returns structured anchors so tests assert behaviour, not markup text.
"""
from __future__ import annotations

import json
import subprocess
from html.parser import HTMLParser
from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "apps" / "dashboard" / "static" / "shell-sidebar.js"


def node_eval(expr: str, data: dict | None = None, path: str = "/"):
    code = "const m=require(%s);const d=%s;const PATH=%s;process.stdout.write(JSON.stringify(%s));" % (
        json.dumps(str(JS)), json.dumps(data or {}), json.dumps(path), expr)
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def render(data: dict, path: str = "/") -> str:
    return node_eval("m.renderSidebar(d, PATH)", data, path)


class _Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[dict] = []
        self._cur: dict | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            a = dict(attrs)
            self._cur = {"href": a.get("href"), "ref": a.get("data-ref"),
                         "active": a.get("aria-current") == "page", "label": ""}
            self.links.append(self._cur)

    def handle_endtag(self, tag):
        if tag == "a":
            self._cur = None

    def handle_data(self, data):
        if self._cur is not None and not self._cur["label"]:
            self._cur["label"] = data.strip()


def sidebar_links(data: dict | None = None, path: str = "/") -> list[dict]:
    p = _Anchors()
    p.feed(render(data or {"projects": [], "attention_count": 0}, path))
    return p.links


def hrefs(data: dict | None = None, path: str = "/") -> set[str]:
    return {l["href"] for l in sidebar_links(data, path)}
