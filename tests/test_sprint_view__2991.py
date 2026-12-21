"""Issue #2991 — one sprint view feeding every surface."""
import json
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
from services.sprint_manager import dispatch_runner, sprint_view  # noqa: E402

PROJECT = "zealchaiwut/commander"
LABEL = "sprint-1991"


def _issues():
    out = []
    for n in range(1, 9):
        out.append({"number": n, "title": f"T{n}", "state": "closed" if n % 2 else "open",
                    "labels": [{"name": LABEL}]})
    return out


def _run(rid, status, outcomes, started):
    return {"run_id": rid, "status": status, "repo": PROJECT, "sprint_label": LABEL,
            "started_at": started, "outcomes": outcomes}


def _oc(n, step, ok, t):
    return {"issue": n, "step": step, "ok": ok, "finished_at": t}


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
         patch.object(db, "get_mirrored_issues", lambda *a, **k: _issues()):
        yield rt


def test_ac1_no_gh_or_git_calls(env):
    import subprocess
    with patch.object(subprocess, "run", side_effect=AssertionError("gh/git")), \
         patch.object(subprocess, "Popen", side_effect=AssertionError("gh/git")), \
         patch.object(subprocess, "check_output", side_effect=AssertionError("gh/git")):
        v = sprint_view.build_sprint_view(LABEL, PROJECT)
    assert len(v["tickets"]) == 8
    assert {t["state"] for t in v["tickets"]} == {"open", "closed"}


def test_ac2_two_runs_all_tickets_latest_status(env):
    first = [_oc(n, "coder", True, f"2026-12-01T00:0{n}:00Z") for n in range(1, 9)]
    first += [_oc(n, "tester", True, f"2026-12-01T01:0{n}:00Z") for n in range(1, 9)]
    second = [_oc(2, "coder", False, "2026-12-02T00:01:00Z"),
              _oc(5, "coder", True, "2026-12-02T00:02:00Z")]
    (env / "dispatch-a.json").write_text(json.dumps(_run("a", "done", first, "2026-12-01T00:00:00Z")))
    (env / "dispatch-b.json").write_text(json.dumps(_run("b", "done", second, "2026-12-02T00:00:00Z")))
    v = sprint_view.build_sprint_view(LABEL, PROJECT, live=[])
    by = {t["number"]: t["status"] for t in v["tickets"]}
    assert len(by) == 8
    assert by[2] == "failed" and by[5] == "coded"
    assert by[1] == "done" and by[8] == "done"


def test_ac3_live_run_running_on_every_surface(env):
    (env / "dispatch-l.json").write_text(json.dumps(
        _run("l", "running", [_oc(1, "coder", True, "2026-12-03T00:00:00Z")], "2026-12-03T00:00:00Z")))
    db.record_sprint_start(LABEL, PROJECT)
    v = sprint_view.build_sprint_view(LABEL, PROJECT)
    assert v["running"] is True and v["status"] == "running"
    c = TestClient(srv.app)
    side = c.get("/api/sidebar", headers={"host": "localhost"}).json()
    assert any((p.get("sprint_running") or {}).get("label") == LABEL for p in side["projects"])
    st = c.get("/api/status/sprints").json()
    assert any(s.get("label") == LABEL and s.get("state") == "running" for s in st)
    board = c.get(f"/api/board?project={PROJECT}").json()
    assert LABEL in [x.get("label") or x.get("sprint_label") for x in board["sections"]["running"]]
    hist = c.get(f"/api/sprints/history?project={PROJECT}&limit=50").json()
    recs = hist if isinstance(hist, list) else hist.get("sprints", hist.get("items", []))
    rec = [r for r in recs if r.get("label") == LABEL]
    assert rec and rec[0]["lifecycle_state"] == "running"
    assert len(rec[0].get("issues") or []) == 8


def test_ac4_surfaces_use_sprint_view(env):
    (env / "dispatch-l.json").write_text(json.dumps(
        _run("l", "running", [_oc(1, "coder", True, "2026-12-03T00:00:00Z")], "2026-12-03T00:00:00Z")))
    db.record_sprint_start(LABEL, PROJECT)
    real = sprint_view.build_sprint_view
    import snapshot_cache
    snapshot_cache.clear()
    from routers import board_cache
    board_cache.invalidate_board(PROJECT)
    c = TestClient(srv.app)
    urls = ["/api/sidebar", "/api/status", "/api/status/sprints",
            f"/api/board?project={PROJECT}", "/api/overview/projects",
            "/api/overview/attention", f"/api/sprints/history?project={PROJECT}&limit=50",
            f"/api/running?project={PROJECT}"]
    missed = []
    for u in urls:
        calls = []

        def spy(*a, **k):
            calls.append(1)
            return real(*a, **k)
        with patch.object(sprint_view, "build_sprint_view", spy):
            r = c.get(u, headers={"host": "localhost"})
        if not calls:
            missed.append((u, r.status_code))
    assert not missed, f"surfaces that never called build_sprint_view: {missed}"
