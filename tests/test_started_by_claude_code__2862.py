"""AC tests for #2862: started_by from X-Commander-Client header; last-run results."""
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
import server as srv  # noqa: E402
from routers import sprints as sp  # noqa: E402


def _dispatch(headers=None, body_extra=None):
    run = MagicMock()
    run.to_dict.return_value = {"run_id": "r1"}
    start = MagicMock(return_value=run)
    body = {"tickets": [1], "repo": "o/r"}
    body.update(body_extra or {})
    with patch.object(sp, "_commander_repo_root", return_value=ROOT), \
         patch.object(sp, "_reuse_or_refuse_active", return_value=None), \
         patch.object(sp, "_resolve_dispatch_tickets", return_value=[1]), \
         patch("services.sprint_manager.dispatch_runner.load_project_config", return_value=MagicMock(repo_name="o/r")), \
         patch("services.sprint_manager.dispatch_runner.start_run", start), \
         patch("services.sprint_manager.sprint_branch.ensure_sprint_branch", return_value=None):
        client = TestClient(srv.app)
        r = client.post("/api/sprints/sprint-1/dispatch", json=body, headers=headers or {})
    assert r.status_code == 200, r.text
    return start.call_args.kwargs["started_by"]


def test_ac1_header_stores_claude_code():
    assert _dispatch({"X-Commander-Client": "claude-code"}) == "Claude Code"


def test_ac1_header_case_insensitive_overrides_body():
    assert _dispatch({"X-Commander-Client": "Claude-Code"}, {"started_by": "dashboard"}) == "Claude Code"


def test_ac1_without_header_keeps_old_value():
    assert _dispatch() == "api"
    assert _dispatch(body_extra={"started_by": "dashboard"}) == "dashboard"


def test_ac1_unknown_header_keeps_old_value():
    assert _dispatch({"X-Commander-Client": "curl"}) == "api"
