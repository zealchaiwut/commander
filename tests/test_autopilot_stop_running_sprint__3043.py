"""AC tests for #3043 (in-process, no live HTTP/gh)."""
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from routers import autopilot as api  # noqa: E402
from services.sprint_manager import autopilot_runner as ar  # noqa: E402
from services.sprint_manager import dispatch_runner as dr  # noqa: E402
from services.sprint_manager.autopilot_runner import AutopilotOps  # noqa: E402

REPO = "o/a"


def _proj(root):
    from contextlib import ExitStack
    es = ExitStack()
    es.enter_context(patch("project_resolver.resolve_project_repo", return_value=REPO))
    es.enter_context(patch("project_resolver.resolve_project_path", return_value=root))
    es.enter_context(patch.object(api, "_repo_root", return_value=root))
    return es


@pytest.fixture(autouse=True)
def fast_watch(monkeypatch):
    monkeypatch.setattr(ar, "STOP_WATCH_SECONDS", 0.05)


def _run(tmp_path, policy=None, stop_at=None, sprints=("sprint-1",), stop_after_start=False,
         now_fn=None):
    """Drive a fake blocking dispatch that only ends when stop_run is called."""
    ended = threading.Event()
    started = threading.Event()
    calls = {"stop_run": [], "dispatch": []}

    def dispatch(label, tickets):
        calls["dispatch"].append(label)
        started.set()
        if not ended.wait(5):
            raise AssertionError("sprint was never stopped")
        return {"run_id": "run-1", "ok": False, "failed": []}

    def stop_run(rid, kill):
        calls["stop_run"].append((rid, kill))
        ended.set()

    ops = AutopilotOps(
        active_run=lambda: ({"run_id": "run-1", "sprint_label": "other"} if started.is_set() else None), wait_run=lambda r: {"ok": True},
        readiness=lambda s: {"ready": True}, preflight_fix=lambda s: {"ok": True},
        open_tickets=lambda s: [1, 2], dispatch=dispatch, stop_run=stop_run,
        wrap_up=lambda s: {"ok": True}, merge=lambda s: {"ok": True},
        wait_slot=lambda w, a: None,
    )
    rec = ar.new_run_record([{"project": REPO, "sprints": list(sprints)}],
                            policy or {"max_sprints_per_queue": 10}, stop_at)
    if stop_after_start:
        def stopper():
            started.wait(5)
            ar.request_stop(rec["autopilot_id"], tmp_path)
        threading.Thread(target=stopper, daemon=True).start()
    kw = {"now_fn": now_fn} if now_fn else {}
    ar.execute_autopilot(rec, lambda p: ops, repo_root=tmp_path, **kw)
    return rec, calls


def test_ac1_stop_writes_dispatch_stop_for_current_run(tmp_path):
    rec, calls = _run(tmp_path, stop_after_start=True)
    assert calls["stop_run"] and calls["stop_run"][0][0] == "run-1"


def test_ac1_build_ops_stop_run_writes_real_dispatch_flag(tmp_path):
    with _proj(tmp_path):
        ops = api.build_ops(REPO)
        ops.stop_run("run-9", False)
    assert dr.stop_flag_path("run-9", tmp_path).exists()


def test_ac2_stop_at_reached_mid_sprint_stops_it(tmp_path):
    t0 = datetime.now(timezone.utc)
    stop_at = (t0 + timedelta(seconds=0.3)).isoformat()
    rec, calls = _run(tmp_path, stop_at=stop_at)
    assert calls["stop_run"] and calls["stop_run"][0][0] == "run-1"
    assert rec["queues"][0]["sprints"][0]["state"] == "stopped"
    assert calls["dispatch"] == ["sprint-1"]


def test_ac2_stop_at_in_past_starts_no_further_ticket(tmp_path):
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    rec, calls = _run(tmp_path, stop_at=past, sprints=("sprint-1", "sprint-2"))
    assert calls["dispatch"] in ([], ["sprint-1"])
    assert "sprint-2" not in calls["dispatch"]


def test_ac3_finish_current_step_true_flag_only(tmp_path):
    _, calls = _run(tmp_path, policy={"finish_current_step": True}, stop_after_start=True)
    assert calls["stop_run"][0][1] is False


def test_ac3_finish_current_step_false_stops_at_once(tmp_path):
    _, calls = _run(tmp_path, policy={"finish_current_step": False}, stop_after_start=True)
    assert calls["stop_run"][0][1] is True


def test_ac3_real_stop_run_kill_flag_differs(tmp_path):
    with _proj(tmp_path), \
         patch.object(dr, "load_run", return_value={"x": 1}), \
         patch.object(dr, "_run_pids", return_value=[4242]), \
         patch.object(dr, "_kill_group") as kg:
        ops = api.build_ops(REPO)
        ops.stop_run("r-a", False)
        kg.assert_not_called()
        ops.stop_run("r-b", True)
        kg.assert_called_once_with(4242)
    assert dr.stop_flag_path("r-a", tmp_path).exists()
    assert dr.stop_flag_path("r-b", tmp_path).exists()


def test_ac4_run_record_says_stopped_not_failed(tmp_path):
    rec, _ = _run(tmp_path, stop_after_start=True, sprints=("sprint-1", "sprint-2"))
    sp = rec["queues"][0]["sprints"]
    assert sp[0]["state"] == "stopped"
    assert sp[0]["state"] != "failed"
    assert "stopped" in sp[0]["detail"]
    assert rec["status"] == "stopped"
    assert sp[1]["state"] != "failed"
