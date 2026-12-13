"""Issue #2853 — completed / hidden sprint states, DB write, Overview uses resolver."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server as srv  # noqa: E402
import db  # noqa: E402
import github_client  # noqa: E402
import projects  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from services.sprint_manager import dispatch_runner, sprint_state  # noqa: E402
from routers import overview  # noqa: E402

PROJECT = "zealchaiwut/commander"
OLD = ["sprint-1022", "sprint-1023", "sprint-1024", "sprint-1024.1", "sprint-1033", "sprint-1036"]


@pytest.fixture
def env(tmp_path):
    rt = tmp_path / ".commander" / "runtime"
    rt.mkdir(parents=True)
    pj = tmp_path / "projects.json"
    pj.write_text(json.dumps([{"repo": PROJECT, "name": "Commander", "icon": "ti-folder",
                               "color": "blue", "active_sprints": {}}]))
    db.init_db()
    with patch.object(dispatch_runner, "_COMMANDER_ROOT", tmp_path), \
         patch.object(projects, "PROJECTS_FILE", pj), \
         patch.object(github_client, "cached_open_issues_with_body", lambda *a, **k: []), \
         patch.object(github_client, "peek_merged_sprint_branches", lambda *a, **k: set()):
        yield tmp_path


def _board_labels(sections):
    out = []
    for name, cards in sections.items():
        if isinstance(cards, list):
            for c in cards:
                if isinstance(c, dict):
                    out.append(c.get("label") or c.get("sprint_label"))
    return out


def _board():
    from routers import board_cache
    board_cache.invalidate_board(PROJECT)
    r = TestClient(srv.app).get(f"/api/board?project={PROJECT}")
    assert r.status_code == 200, r.text[:300]
    return r.json()["sections"]


def _seed(label, state="draft", age_h=0):
    db.ensure_sprint_draft_row(label, PROJECT)
    ts = (datetime.now(timezone.utc) - timedelta(hours=age_h)).isoformat()
    with db.get_conn() as conn:
        conn.execute("UPDATE sprints SET state=?, created_at=? WHERE label=? AND project=?",
                     (state, ts, label, PROJECT))
        conn.commit()


def test_regression_a__running_dispatch_in_running_section(env):
    (env / ".commander" / "runtime" / "dispatch-abc.json").write_text(json.dumps({
        "run_id": "abc", "status": "running", "repo": PROJECT,
        "sprint_label": "sprint-1037", "started_at": "2026-12-13T00:00:00Z"}))
    s = _board()
    assert "sprint-1037" in _board_labels({"running": s["running"]})
    assert "sprint-1037" not in _board_labels({"draft": s["draft"]})
    st = TestClient(srv.app).get("/api/status/sprints").json()
    assert any(x.get("label") == "sprint-1037" and x.get("state") == "running" for x in st)


def test_regression_b__zero_ticket_old_sprints_not_on_board(env):
    merged = {f"sprint/{l}" for l in OLD[:3]}
    for i, l in enumerate(OLD):
        _seed(l, "draft" if l not in OLD[:3] else "ready_to_merge", age_h=100)
    with patch.object(github_client, "peek_merged_sprint_branches", lambda *a, **k: merged):
        s = _board()
    assert not set(OLD) & set(_board_labels(s))


def test_completed__writes_lifecycle_once(env):
    label = "sprint-1033"
    _seed(label, "ready_to_merge", age_h=100)
    merged = {f"sprint/{label}"}
    with patch.object(github_client, "peek_merged_sprint_branches", lambda *a, **k: merged):
        s = _board()
        assert label not in _board_labels(s)
        row1 = db.get_sprint(label, project=PROJECT)
        assert db.canonical_lifecycle(row1["state"]) == "completed"
        _board()
        row2 = db.get_sprint(label, project=PROJECT)
    assert row2["ended_at"] == row1["ended_at"]
    assert db.mark_sprint_completed(label, PROJECT) is False


def test_completed__signed_off_zero_tickets():
    res = sprint_state.resolve_sprint_state("sprint-5", PROJECT, open_issues=[], live=[],
                                            lifecycle="draft", signed_off=True)
    assert res["state"] == "completed" and res["write_completed"] is True


def test_hidden__old_never_ran_row_deleted_young_kept(env):
    _seed("sprint-1022", "draft", age_h=30)
    _seed("sprint-1023", "draft", age_h=2)
    _board()
    assert db.get_sprint("sprint-1022", project=PROJECT) is None
    assert db.get_sprint("sprint-1023", project=PROJECT) is not None


def test_hidden__resolver_state_and_purge_flags():
    now = datetime.now(timezone.utc)
    old = {"created_at": (now - timedelta(hours=25)).isoformat()}
    young = {"created_at": (now - timedelta(hours=1)).isoformat()}
    r1 = sprint_state.resolve_sprint_state("sprint-7", PROJECT, open_issues=[], live=[],
                                           lifecycle="draft", row=old)
    r2 = sprint_state.resolve_sprint_state("sprint-7", PROJECT, open_issues=[], live=[],
                                           lifecycle="draft", row=young)
    assert r1["state"] == "hidden" and r1["purge"] is True
    assert r2["purge"] is False
    ran = dict(old, started_at=now.isoformat())
    r3 = sprint_state.resolve_sprint_state("sprint-7", PROJECT, open_issues=[], live=[],
                                           lifecycle="draft", row=ran)
    assert r3["purge"] is False


def test_what_to_do__no_item_for_completed_or_hidden(env):
    _seed("sprint-1033", "ready_to_merge", age_h=100)   # completed (merged)
    _seed("sprint-1022", "ready_to_merge", age_h=100)   # not merged -> still actionable
    proj = {"repo": PROJECT, "name": "Commander"}
    with patch.object(github_client, "peek_merged_sprint_branches",
                      lambda *a, **k: {"sprint/sprint-1033"}):
        rows = overview._project_rows(proj)
        api = TestClient(srv.app).get("/api/overview/attention").json()
    sprints = {r["sprint"] for r in rows}
    assert "sprint-1033" not in sprints
    assert "sprint-1022" in sprints
    assert "sprint-1033" not in {r["sprint"] for r in api["rows"]}
