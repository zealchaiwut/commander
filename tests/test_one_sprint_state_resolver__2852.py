"""Issue #2852 — one sprint-state resolver shared by board, history, status, sidebar."""
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server as srv  # noqa: E402
import db  # noqa: E402
import projects  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from services.sprint_manager import dispatch_runner, sprint_state  # noqa: E402

PROJECT = "zealchaiwut/commander"
LABEL = "sprint-1037"


@pytest.fixture
def live_env(tmp_path):
    """A live dispatch run for sprint-1037 in a temp runtime dir; no tickets, no DB row."""
    rt = tmp_path / ".commander" / "runtime"
    rt.mkdir(parents=True)
    (rt / "dispatch-abc.json").write_text(json.dumps({
        "run_id": "abc", "status": "running", "repo": PROJECT,
        "sprint_label": LABEL, "started_at": "2026-12-13T00:00:00Z"}))
    pj = tmp_path / "projects.json"
    pj.write_text(json.dumps([{"repo": PROJECT, "name": "Commander", "icon": "ti-folder",
                               "color": "blue", "active_sprints": {}}]))
    db.init_db()
    with patch.object(dispatch_runner, "_COMMANDER_ROOT", tmp_path), \
         patch.object(projects, "PROJECTS_FILE", pj):
        yield tmp_path


def _client():
    return TestClient(srv.app)


def test_resolver__live_dispatch_is_running_on_board_and_in_endpoints(live_env):
    res = sprint_state.resolve_sprint_state(LABEL, PROJECT, open_issues=[])
    assert res["running"] is True and res["on_board"] is True and res["state"] == "running"

    c = _client()
    board = c.get(f"/api/board?project={PROJECT}")
    assert board.status_code == 200, board.text[:300]
    sections = board.json()["sections"]
    running_labels = [x.get("label") or x.get("sprint_label") for x in sections["running"]]
    assert LABEL in running_labels
    for name, cards in sections.items():
        if name != "running" and isinstance(cards, list):
            assert LABEL not in [x.get("label") or x.get("sprint_label") for x in cards if isinstance(x, dict)]

    st = c.get("/api/status/sprints")
    assert st.status_code == 200
    row = [s for s in st.json() if s.get("label") == LABEL]
    assert row and row[0]["state"] == "running"


def test_resolver__four_endpoints_agree_for_same_fixture(live_env):
    c = _client()
    res = sprint_state.resolve_sprint_state(LABEL, PROJECT, open_issues=[])
    assert res["state"] == "running"

    board = c.get(f"/api/board?project={PROJECT}").json()
    in_running = any((x.get("label") or x.get("sprint_label")) == LABEL
                     for x in board["sections"]["running"])

    status = c.get("/api/status/sprints").json()
    status_running = any(s.get("label") == LABEL and s.get("state") == "running" for s in status)

    side = c.get("/api/sidebar", headers={"host": "localhost"}).json()
    sidebar_running = any((p.get("sprint_running") or {}).get("label") == LABEL
                          for p in side["projects"])

    hist = c.get(f"/api/sprints/history?project={PROJECT}&limit=50").json()
    recs = hist.get("sprints") or hist.get("items") or hist.get("records") or []
    hist_rows = [r for r in recs if r.get("label") == LABEL]
    # History only lists known sprints; if present it must agree.
    hist_ok = all(r.get("lifecycle_state") == "running" for r in hist_rows)

    assert in_running and status_running and sidebar_running and hist_ok


def test_history__stale_db_row_overridden_by_live_run(live_env):
    from routers.sprint_history_service import _apply_live_running
    recs = [{"label": LABEL, "project": PROJECT, "lifecycle_state": "failed"},
            {"label": "sprint-9", "project": PROJECT, "lifecycle_state": "failed"}]
    _apply_live_running(recs, PROJECT)
    assert recs[0]["lifecycle_state"] == "running"
    assert recs[1]["lifecycle_state"] == "failed"


def test_resolver__zero_open_tickets_not_running_is_off_board(tmp_path):
    with patch.object(dispatch_runner, "_COMMANDER_ROOT", tmp_path):
        res = sprint_state.resolve_sprint_state(
            "sprint-5", PROJECT, open_issues=[], live=[], lifecycle="unknown")
        closed = [{"state": "closed", "labels": [{"name": "sprint-5"}]}]
        res2 = sprint_state.resolve_sprint_state(
            "sprint-5", PROJECT, open_issues=closed, live=[], lifecycle="unknown")
        opened = [{"state": "open", "labels": [{"name": "sprint-5"}]}]
        res3 = sprint_state.resolve_sprint_state(
            "sprint-5", PROJECT, open_issues=opened, live=[], lifecycle="unknown")
    for r in (res, res2):
        assert r["on_board"] is False and r["running"] is False and r["open_ticket_count"] == 0
    assert res3["on_board"] is True and res3["open_ticket_count"] == 1 and res3["state"] == "draft"


def test_resolver__makes_no_gh_or_git_call(live_env):
    def boom(*a, **k):
        pytest.fail("subprocess called from resolver")
    import github_client
    with patch.object(subprocess, "run", boom), patch.object(subprocess, "check_output", boom), \
         patch.object(subprocess, "Popen", boom), patch.object(github_client, "_run", boom):
        res = sprint_state.resolve_sprint_state(LABEL, PROJECT)
        sprint_state.resolve_sprint_state("sprint-5", PROJECT, open_issues=[], live=[])
    assert res["running"] is True
