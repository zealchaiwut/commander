"""Issue #2497 — Plan view helper text removal + design contract."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")
os.environ.setdefault("COMMANDER_DISABLE_NEON", "1")

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402

client = TestClient(server.app, raise_server_exceptions=False)


def test_served_plan_and_board_pages_have_no_helper_text():
    for tab in ("plan", "sprint-mgmt", "board"):
        r = client.get(f"/project/commander/{tab}", follow_redirects=True)
        assert r.status_code == 200
        assert "POST /api/sprints/" not in r.text


def test_served_bundle_has_no_helper_text():
    r = client.get("/static/dist/bundle.js")
    assert r.status_code == 200
    assert "POST /api/sprints/" not in r.text


def test_design_contract():
    c = json.loads((REPO_ROOT / "references/issue-2497/design-contract.json").read_text())
    assert c["mock"] == "docs/design/commander-ui-revamp/Plan.html"
    assert c["canvas"] == "https://claude.ai/artifact/3sSB9qxGdwP4gpLfyZ9kBc#artboard-Plan"
    allowed = {"plan.sprint-row-running", "plan.sprint-row-ready", "plan.sprint-actions-menu"}
    found = set()
    for s in c["selectors"]:
        m = re.fullmatch(r'\[data-ref="([^"]+)"\]', s)
        assert m, s
        found.add(m.group(1))
    assert found == allowed
