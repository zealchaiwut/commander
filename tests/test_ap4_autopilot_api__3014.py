"""AC tests for #3014 autopilot API and events (in-process, no live HTTP)."""
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from routers import autopilot as api  # noqa: E402
from routers.auth import bearer_auth_gate  # noqa: E402
from services.sprint_manager import autopilot_runner as ar  # noqa: E402
from services.sprint_manager import autopilot_view as av  # noqa: E402

GS = "services.sprint_manager.settings_repo.get_setting"
BODY = {"projects": [{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]}]}


def _bounds(readiness=None, running=None, minutes=30):
    readiness = readiness or {}
    return (lambda: ["sprint-1", "sprint-2", "sprint-3"],
            lambda s: readiness.get(s, {"ready": True}),
            lambda: running,
            lambda s: minutes)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_API_TOKEN", "sekret")
    app = FastAPI()

    @app.middleware("http")
    async def gate(request: Request, call_next):
        denied = bearer_auth_gate(request)
        return denied if denied is not None else await call_next(request)

    app.include_router(api.router)
    started = []
    state = {"b": _bounds()}
    with patch.object(api, "_repo_root", return_value=tmp_path), \
            patch.object(api, "_project_boundaries", lambda p: state["b"]), \
            patch.object(ar, "start_autopilot", lambda rec, ops, repo_root: started.append(rec)), \
            patch(GS, return_value={}):
        c = TestClient(app, headers={"Authorization": "Bearer sekret"})
        yield c, tmp_path, started, state, app


def _make_run(root, status="running", **kw):
    rec = ar.new_run_record(BODY["projects"], {})
    rec["status"] = status
    rec.update(kw)
    ar.save_run(rec, root)
    return rec


def test_ac1_start_returns_shape_and_requires_token(env):
    c, root, started, _, app = env
    anon = TestClient(app)
    assert anon.post("/api/autopilot", json=BODY).status_code == 401
    assert started == []
    r = c.post("/api/autopilot", json=BODY)
    assert r.status_code == 200
    d = r.json()
    assert d["autopilot_id"] == started[0]["autopilot_id"]
    assert [s["label"] for s in d["queues"][0]["sprints"]] == ["sprint-1", "sprint-2"]
    assert d["est_end"]
    lane = d["est_lanes"]["o/a"]
    assert [l["sprint"] for l in lane] == ["sprint-1", "sprint-2"]
    assert lane[0]["end"] == lane[1]["start"] and lane[0]["start"] < lane[0]["end"]


def test_ac2_preview_readiness_states_no_side_effects(env):
    c, root, started, state, _ = env
    state["b"] = _bounds(readiness={"sprint-2": {"ready": False, "reason": "missing AC"},
                                    "sprint-3": {"excluded": True, "reason": "empty"}},
                         running="sprint-1")
    body = {"projects": [{"project": "o/a", "sprints": ["sprint-1", "sprint-2", "sprint-3"]}]}
    r = c.post("/api/autopilot/preview", json=body)
    assert r.status_code == 200
    d = r.json()
    got = {s["label"]: s for s in d["queues"][0]["sprints"]}
    assert got["sprint-1"]["readiness"] == "running_joins_first"
    assert got["sprint-2"]["readiness"] == "fix_first" and got["sprint-2"]["reason"] == "missing AC"
    assert got["sprint-3"]["readiness"] == "excluded" and got["sprint-3"]["reason"] == "empty"
    assert "est_lanes" in d and "est_end" in d
    assert started == [] and av.list_runs(root) == []
    state["b"] = _bounds()
    ready = c.post("/api/autopilot/preview", json=BODY).json()
    assert {s["readiness"] for s in ready["queues"][0]["sprints"]} == {"ready"}


def test_ac2_all_ready_excludes_unready(env):
    c, _, _, state, _ = env
    state["b"] = _bounds(readiness={"sprint-2": {"ready": False, "reason": "x"}})
    d = c.post("/api/autopilot/preview",
               json={"projects": [{"project": "o/a", "sprints": "all_ready"}]}).json()
    s = d["queues"][0]["sprints"]
    assert [x["readiness"] for x in s] == ["ready", "ready", "excluded"][:0] or \
        [x["label"] for x in s if x["readiness"] == "ready"] == ["sprint-1", "sprint-3"]
    assert next(x for x in s if x["label"] == "sprint-2")["readiness"] == "excluded"


def test_ac3_get_active_latest(env):
    c, root, _, _, _ = env
    assert c.get("/api/autopilot/active").json() is None
    assert c.get("/api/autopilot/latest").json() is None
    old = _make_run(root, status="done", started_at="2026-01-01T00:00:00+00:00")
    assert c.get("/api/autopilot/active").json() is None
    assert c.get("/api/autopilot/latest").json()["autopilot_id"] == old["autopilot_id"]
    act = _make_run(root, started_at="2026-02-01T00:00:00+00:00")
    act["actions"] = [{"id": 1}]
    act["queues"][0]["sprints"][0]["state"] = "coding"
    act["queues"][0]["sprints"][1]["failed"] = [5]
    ar.save_run(act, root)
    assert c.get("/api/autopilot/active").json()["autopilot_id"] == act["autopilot_id"]
    assert c.get("/api/autopilot/latest").json()["autopilot_id"] == act["autopilot_id"]
    d = c.get(f"/api/autopilot/{act['autopilot_id']}").json()
    assert d["repairs_count"] == 1
    assert d["current_step"] == {"project": "o/a", "sprint": "sprint-1", "step": "coding"}
    assert d["parked"][0]["tickets"] == [5]
    assert d["queues"][0]["position"]["y"] == 2
    assert c.get("/api/autopilot/nope").status_code == 404


def test_ac4_pause_resume_stop(env):
    c, root, _, _, _ = env
    rec = _make_run(root)
    base = f"/api/autopilot/{rec['autopilot_id']}"
    assert c.post(base + "/pause").status_code == 200
    assert c.get(base).json()["status"] == "paused"
    assert c.post(base + "/resume").status_code == 200
    assert c.get(base).json()["status"] == "running"
    assert c.post(base + "/stop").status_code == 200
    assert c.get(base).json()["status"] == "stopping"
    # runner finishes the step then ends
    rec = ar.load_run(rec["autopilot_id"], root)
    rec["status"] = "stopped"
    ar.save_run(rec, root)
    assert c.get(base).json()["status"] == "stopped"
    assert c.post("/api/autopilot/nope/stop").status_code == 404
    assert c.post(f"{base}x/pause").status_code == 404


def test_ac5_report_and_actions(env):
    c, root, _, _, _ = env
    rec = _make_run(root)
    ar.log_repair(rec, "o/a", "sprint-1", "L1", "fix_labels", True, reversible=True)
    ar.save_run(rec, root)
    base = f"/api/autopilot/{rec['autopilot_id']}"
    rep = c.get(base + "/report").json()
    assert rec["autopilot_id"] in rep["markdown"] and "sprint-1" in rep["markdown"]
    assert rep["json"]["repairs_count"] == 1
    acts = c.get(base + "/actions").json()["actions"]
    assert acts[0]["action"] == "fix_labels" and acts[0]["reversible"] is True
    assert c.get("/api/autopilot/nope/report").status_code == 404
    assert c.get("/api/autopilot/nope/actions").status_code == 404


def test_ac6_events_emitted_through_runner(tmp_path):
    seen = []
    ops_calls = AutopilotOpsFactory()
    rec = ar.new_run_record([{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]}],
                            {"max_sprints_per_queue": 10})
    old = ar.event_sink
    ar.event_sink = lambda t, p, r, pl: seen.append(t)
    try:
        ar.execute_autopilot(rec, lambda p: ops_calls.ops(failed=False), repo_root=tmp_path)
        ar.log_repair(rec, "o/a", "sprint-1", "L1", "x", True)
        rec2 = ar.new_run_record([{"project": "o/a", "sprints": ["sprint-1"]}],
                                 {"max_sprints_per_queue": 10})
        ar.execute_autopilot(rec2, lambda p: ops_calls.ops(failed=True), repo_root=tmp_path)
        rec3 = ar.new_run_record([{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]}],
                                 {"max_sprints_per_queue": 10})
        ar.execute_autopilot(rec3, lambda p: ops_calls.ops(failed=False, merged=()), repo_root=tmp_path)
    finally:
        ar.event_sink = old
    for t in ("autopilot_started", "queue_advanced", "sprint_merged", "repair_applied",
              "ticket_parked", "queue_stopped", "autopilot_finished"):
        assert t in seen, t
    assert set(seen) <= set(ar.EVENT_TYPES)


class AutopilotOpsFactory:
    def ops(self, failed, merged=(1,)):
        return ar.AutopilotOps(
            active_run=lambda: None, wait_run=lambda r: {"ok": True, "failed": []},
            readiness=lambda s: {"ready": True}, preflight_fix=lambda s: {"ok": True},
            open_tickets=lambda s: [1, 2],
            dispatch=lambda s, t: {"run_id": "r", "ok": not failed, "failed": [2] if failed else []},
            wrap_up=lambda s: {"ok": True}, merge=lambda s: {"ok": True},
            merged_tickets=lambda s: list(merged), usage_pct=None,
            mark_pending_signoff=lambda s: None)


def test_ac7_status_and_sidebar_summary(tmp_path):
    rec = _make_run(tmp_path, stop_at="2026-12-23T07:00:00+00:00")
    rec["queues"][0]["sprints"][0]["state"] = "done"
    ar.save_run(rec, tmp_path)
    s = av.project_summary(tmp_path)["o/a"]
    assert s["position"]["x"] == 2 and s["position"]["y"] == 2
    assert s["stop_at"] == "2026-12-23T07:00:00+00:00"
    from routers import status
    projects = [{"project": "o/a"}, {"project": "o/b"}]
    with patch("routers.sprints._commander_repo_root", return_value=tmp_path):
        status._attach_autopilot(projects)
    assert projects[0]["autopilot"]["position"]["y"] == 2
    assert projects[1]["autopilot"] is None
