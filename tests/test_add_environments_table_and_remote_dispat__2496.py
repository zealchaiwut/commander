"""Issue #2496: Overview environments table + disabled Remote dispatch. No live HTTP."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))

import server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def _page() -> str:
    r = TestClient(server.app).get("/")
    assert r.status_code == 200
    return r.text


def test_environments_container_served():
    assert 'data-ref="overview.environments"' in _page()


def test_remote_dispatch_disabled_button_with_later_marker():
    html = _page()
    m = re.search(r"<button[^>]*data-ref=\"overview\.remote-dispatch\"[^>]*>(.*?)</button>", html, re.S)
    assert m, "remote-dispatch must be a real button"
    tag = m.group(0)
    assert re.search(r"\sdisabled[\s>]", tag) and 'aria-disabled="true"' in tag
    assert "Remote dispatch" in m.group(1) and "later" in m.group(1)
    assert "onclick" not in tag.lower() and "href" not in tag.lower()


def test_environment_table_behaviour_node():
    r = subprocess.run(
        ["node", "--test", str(_ROOT / "tests/frontend/overview-environments-2496.test.mjs")],
        capture_output=True, text=True, cwd=_ROOT,
    )
    assert r.returncode == 0, r.stdout + r.stderr
