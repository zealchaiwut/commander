"""AC tests for #3044 (in-process, no live HTTP/gh)."""
import sys
import threading
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from routers import autopilot as api  # noqa: E402
from services.sprint_manager import autopilot_runner as ar  # noqa: E402
from services.sprint_manager.autopilot_runner import AutopilotOps  # noqa: E402

REPO = "o/a"


def _client(root, active_rec=None):
    app = FastAPI()
    app.include_router(api.router)
    es = ExitStack()
    es.enter_context(patch.object(api, "_repo_root", return_value=root))
    es.enter_context(patch.object(api, "_validate_start", return_value=MagicMock(
        model_dump=lambda: {}, stop_at=None)))
    es.enter_context(patch.object(api, "resolve_stop_at",
                                  return_value=MagicMock(isoformat=lambda: "2099-01-01T00:00:00+00:00")))
    es.enter_context(patch.object(api, "_preview", return_value={
        "queues": [{"project": REPO, "sprints": [{"label": "sprint-1", "readiness": "ready"}]}],
        "est_end": None, "est_lanes": []}))
    es.enter_context(patch("project_resolver.resolve_project_repo", side_effect=lambda p: p))
    started = es.enter_context(patch.object(ar, "start_autopilot"))
    return es, TestClient(app), started


BODY = {"projects": [{"project": REPO}]}


def test_ac1_second_autopilot_start_returns_409_and_spawns_nothing(tmp_path):
    es, c, started = _client(tmp_path)
    with es:
        r1 = c.post("/api/autopilot", json=BODY)
        assert r1.status_code == 200, r1.text
        assert started.call_count == 1
        # persist first run as active, as the real runner does
        rec = ar.new_run_record([{"project": REPO, "sprints": ["sprint-1"]}], {}, None)
        ar.save_run(rec, tmp_path)
        r2 = c.post("/api/autopilot", json=BODY)
        assert r2.status_code == 409
        assert started.call_count == 1


def test_ac1_finished_run_does_not_block(tmp_path):
    es, c, started = _client(tmp_path)
    with es:
        rec = ar.new_run_record([{"project": REPO, "sprints": ["sprint-1"]}], {}, None)
        rec["status"] = "done"
        ar.save_run(rec, tmp_path)
        assert c.post("/api/autopilot", json=BODY).status_code == 200
        assert started.call_count == 1


def test_out_of_scope_other_project_allowed(tmp_path):
    es, c, started = _client(tmp_path)
    with es:
        rec = ar.new_run_record([{"project": "o/other", "sprints": ["sprint-1"]}], {}, None)
        ar.save_run(rec, tmp_path)
        assert c.post("/api/autopilot", json=BODY).status_code == 200


def _dispatch_ops(tmp_path):
    es = ExitStack()
    es.enter_context(patch("project_resolver.resolve_project_repo", return_value=REPO))
    es.enter_context(patch("project_resolver.resolve_project_path", return_value=tmp_path))
    es.enter_context(patch.object(api, "_repo_root", return_value=tmp_path))
    es.enter_context(patch("services.sprint_manager.sprint_branch.ensure_sprint_branch",
                           return_value="sprint/sprint-1"))
    es.enter_context(patch.object(api, "load_project_config", return_value={}, create=True))
    return es


def test_ac2_dispatch_refused_when_other_run_active_and_spawns_nothing(tmp_path):
    from fastapi.responses import JSONResponse
    with _dispatch_ops(tmp_path), \
         patch("routers.sprints._reuse_or_refuse_active",
               return_value=JSONResponse(status_code=409, content={})) as chk, \
         patch.object(api, "start_overnight", create=True) as so:
        ops = api.build_ops(REPO)
        with pytest.raises(RuntimeError, match="already active"):
            ops.dispatch("sprint-2", [1])
        chk.assert_called_once()
        so.assert_not_called()


def test_ac2_dispatch_uses_real_check_with_active_dispatch_run(tmp_path):
    with _dispatch_ops(tmp_path), \
         patch("services.sprint_manager.dispatch_runner.list_dispatch_runs",
               return_value=[{"run_id": "r1", "sprint_label": "sprint-9"}]), \
         patch.object(api, "start_overnight", create=True) as so:
        ops = api.build_ops(REPO)
        with pytest.raises(RuntimeError, match="already active"):
            ops.dispatch("sprint-2", [1])
        so.assert_not_called()


def test_ac3_attach_to_already_active_sprint_run_still_works(tmp_path):
    dispatched = []
    ops = AutopilotOps(
        active_run=lambda: {"run_id": "run-1", "sprint_label": "sprint-1"},
        wait_run=lambda r: {"ok": True},
        readiness=lambda s: {"ready": True}, preflight_fix=lambda s: {"ok": True},
        open_tickets=lambda s: [1], dispatch=lambda s, t: dispatched.append(s) or {},
        stop_run=lambda r, k: None, wrap_up=lambda s: {"ok": True},
        merge=lambda s: {"ok": True}, wait_slot=lambda w, a: None)
    rec = ar.new_run_record([{"project": REPO, "sprints": ["sprint-1"]}], {}, None)
    ar.execute_autopilot(rec, lambda p: ops, repo_root=tmp_path)
    sp = rec["queues"][0]["sprints"][0]
    assert dispatched == []
    assert sp["attached"] is True
    assert sp["state"] != "failed"
