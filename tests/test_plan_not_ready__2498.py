"""Issue #2498 — contract file + preflight response shape consumed by the Plan not-ready UI."""
import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))


def test_design_contract():
    c = json.loads((REPO_ROOT / "references/issue-2498/design-contract.json").read_text())
    assert c["mock"] == "docs/design/commander-ui-revamp/Plan.html"
    assert c["canvas"] == "https://claude.ai/artifact/3sSB9qxGdwP4gpLfyZ9kBc#artboard-Plan"
    assert set(c["objects"]) == {"plan.sprint-not-ready", "plan.readiness-checklist"}
    assert c["selectors"]
    for s in c["selectors"]:
        assert re.fullmatch(r'\[data-ref="[^"]+"\]', s)


def test_preflight_response_shape_for_ui(tmp_path):
    from fastapi.testclient import TestClient
    import server as srv

    issues = [
        {"number": 5, "title": "No AC here", "body": "nothing", "labels": []},
        {"number": 6, "title": "Has AC", "body": "## Acceptance Criteria\n- [ ] thing works\n",
         "labels": [{"name": "size-S"}]},
    ]
    with patch.object(srv, "_get_sprint_issues", lambda p, l: issues), \
            patch.object(srv, "_project_root_path", lambda p: tmp_path):
        client = TestClient(srv.app, raise_server_exceptions=False)
        r = client.get("/api/sprints/sprint-99/preflight", params={"project": "o/r"})
    assert r.status_code == 200
    body = r.json()
    assert "ok" in body and "warnings" in body
    for k in ("missing_ac", "unestimated"):
        assert isinstance(body["warnings"][k], list)
    assert "#5" in body["warnings"]["missing_ac"]
    assert "#6" not in body["warnings"]["missing_ac"]
    tickets = body["dag"]["tickets"]
    assert {t["number"] for t in tickets} == {5, 6}
    for t in tickets:
        assert {"id", "number", "title", "size"} <= set(t)


def test_preflight_fix_route_registered_post_only():
    from fastapi.testclient import TestClient
    import server as srv
    spec = TestClient(srv.app).get("/openapi.json").json()
    path = spec["paths"]["/api/sprints/{sprint_label}/preflight-fix"]
    assert set(path) == {"post"}
    assert set(spec["paths"]["/api/sprints/{sprint_label}/preflight"]) == {"get"}
