"""#3056 — one sprint state across Plan (board) and Overview."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

PROJECT = "owner/repo"


def _issue(n, labels):
    return {"number": n, "title": f"t{n}", "state": "open", "body": "## Acceptance Criteria\n- [ ] x",
            "labels": [{"name": x} for x in labels],
            "html_url": f"https://github.com/owner/repo/issues/{n}"}


ISSUES = [_issue(1, ["sprint-38", "UAT"]), _issue(2, ["sprint-39", "backlog"])]
ROWS = [
    {"label": "sprint-38", "project": PROJECT, "state": "draft", "parent_label": None, "run_ingested_at": None},
    {"label": "sprint-39", "project": PROJECT, "state": "draft", "parent_label": None, "run_ingested_at": None},
]


def _board():
    import db as real_db
    mock_db = MagicMock()
    mock_db.list_sprints_lifecycle.return_value = ROWS
    mock_db.get_sprint.return_value = None
    mock_db.canonical_lifecycle.side_effect = real_db.canonical_lifecycle
    mock_gc = MagicMock()
    mock_gc.cached_open_issues_with_body.return_value = list(ISSUES)
    mock_gc.get_repo_for_operation.return_value = PROJECT
    mock_ss = MagicMock()
    mock_ss.current.side_effect = lambda label, project=None: "draft"
    stats = MagicMock()
    stats.sprint_run_stats.return_value = {"label": "x", "has_runs": False, "split": [], "tickets": []}
    srv = MagicMock()
    srv._DAG_BUILDER_AVAILABLE = False
    srv._build_dag = None
    srv.build_effective_response.return_value = {}
    srv._settings_repo.get_setting.return_value = {}
    srv.APP_CONFIG_KEY = "app_config"
    from routers import board_service as bs
    with (patch.object(bs, "db", mock_db), patch.object(bs, "github_client", mock_gc),
          patch.object(bs, "_run_stats_service", return_value=stats),
          patch.dict(sys.modules, {"sprint_state": mock_ss}),
          patch.object(bs, "_server", return_value=srv)):
        return bs.assemble_board(PROJECT)


def _overview_rows():
    from routers import overview
    import db, github_client as gc
    with patch.object(gc, "cached_open_issues_with_body", lambda repo: list(ISSUES)), \
         patch.object(gc, "list_all_open_issues", lambda repo_name=None: list(ISSUES)), \
         patch.object(gc, "list_issues", lambda *a, **k: []), \
         patch.object(db, "list_sprints_lifecycle", lambda: ROWS):
        return overview._project_rows({"repo": PROJECT})


def test_ac1_shared_predicate_used_by_both():
    from services.sprint_manager import sprint_state as ss
    assert ss.uat_waiting_count("sprint-38", ISSUES) == 1
    assert ss.uat_waiting_count("sprint-39", ISSUES) == 0
    assert ss.uat_waiting_count("sprint-38", [dict(ISSUES[0], state="closed")]) == 0


def test_ac2_uat_waiting_sprint_not_in_drafts():
    sections = _board()["sections"]
    assert "sprint-38" not in [c["label"] for c in sections["draft"]]
    assert "sprint-38" in [c["label"] for c in sections["needs_signoff"]]
    assert "sprint-39" in [c["label"] for c in sections["draft"]]


def test_ac3_absent_from_drafts_present_in_whattodo_and_overview():
    sections = _board()["sections"]
    assert "sprint-38" not in [c["label"] for c in sections["draft"]]
    out = subprocess.run(["node", "--input-type=module", "-e", f"""
import * as B from '{ROOT}/apps/dashboard/static/src/sprint-board/board-render.js';
const d = B._smgmtAggToRenderData({{sections: {__import__('json').dumps(sections)}, backlog: {{}}}});
console.log(JSON.stringify(d._signoffWaiting));
"""], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "sprint-38" in out.stdout
    rows = _overview_rows()
    assert any(r.get("sprint") == "sprint-38" and r["kind"] in ("uat_waiting", "sign_off") or
               (r.get("sprint") == "sprint-38" and "sign" in str(r).lower()) for r in rows), rows
