"""AC tests for #3049 (in-process, no live HTTP/gh)."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from services.sprint_manager import autopilot_runner as ar  # noqa: E402
from services.sprint_manager import dispatch_runner as dr  # noqa: E402

REPO = "o/a"
LABEL = "sprint-1"


class _Die(BaseException):
    """Simulates the process dying mid-dispatch (not caught by `except Exception`)."""


def _rec():
    return ar.new_run_record([{"project": REPO, "sprints": [LABEL]}], {"max_sprints_per_queue": 10})


def _sprint(tmp_path, rec):
    return ar.load_run(rec["autopilot_id"], tmp_path)["queues"][0]["sprints"][0]


def _ops(dispatch, wait_run=None, open_tickets=None):
    return ar.AutopilotOps(
        active_run=lambda: None,
        wait_run=wait_run or (lambda r: {"ok": True, "failed": []}),
        readiness=lambda s: {"ready": True}, preflight_fix=lambda s: {"ok": True},
        open_tickets=open_tickets or (lambda s: [1, 2]),
        dispatch=dispatch,
        wrap_up=lambda s, rid=None: {"ok": True}, merge=lambda s, rid=None: {"ok": True},
        wait_slot=lambda w, a: None)


def test_ac1_start_run_reports_run_id_before_any_ticket_runs(tmp_path):
    order = []
    with patch.object(dr, "execute_run", side_effect=lambda *a, **k: order.append("execute")):
        run = dr.start_run(LABEL, [1, 2], repo=REPO, repo_root=tmp_path, cwd=tmp_path, background=False,
                           on_created=lambda rid: order.append(("created", rid)))
    assert order[0][0] == "created" and order[1] == "execute"
    assert dr.load_run(order[0][1], tmp_path) is not None  # record already on disk


def test_ac1_runner_persists_run_id_before_dispatch_returns(tmp_path):
    rec = _rec()
    seen = {}

    def dispatch(label, tickets, on_run_created=None):
        on_run_created("run-early")
        # Disk already has the run_id while the dispatch is still blocking.
        seen["disk"] = _sprint(tmp_path, rec).get("run_id")
        return {"run_id": "run-early", "ok": True, "failed": []}

    ar.execute_autopilot(rec, lambda p: _ops(dispatch), repo_root=tmp_path)
    assert seen["disk"] == "run-early"


def test_ac2_ac3_restart_during_autopilot_owned_dispatch_parks_in_progress_ticket(tmp_path):
    rec = _rec()
    calls = {"dispatch": 0}
    snap = {}

    def dying_dispatch(label, tickets, on_run_created=None):
        calls["dispatch"] += 1
        on_run_created("run-own")   # run created, ticket 1 in progress ...
        # ... process dies here: freeze exactly what is on disk at this instant.
        path = ar.autopilot_path(rec["autopilot_id"], tmp_path)
        snap["text"] = path.read_text()
        raise _Die()

    # First process: dies mid-dispatch (thread ends with record still running).
    try:
        ar.execute_autopilot(rec, lambda p: _ops(dying_dispatch), repo_root=tmp_path)
    except BaseException:
        pass
    # A real crash writes nothing after this point; restore the frozen record.
    ar.autopilot_path(rec["autopilot_id"], tmp_path).write_text(snap["text"])
    saved = _sprint(tmp_path, rec)
    assert saved["run_id"] == "run-own"
    assert saved["state"] not in ar.TERMINAL_SPRINT

    # Restart: the in-progress ticket 1 of the interrupted run is reported failed.
    waited = []

    def wait_run(rid):
        waited.append(rid)
        return {"ok": False, "failed": [1]}

    def no_redispatch(*a, **k):
        raise AssertionError("must not dispatch a duplicate run")

    ops2 = _ops(no_redispatch, wait_run=wait_run, open_tickets=lambda s: [2])
    ar.resume_interrupted(lambda p: ops2, repo_root=tmp_path, background=False)
    final = _sprint(tmp_path, rec)
    assert waited == ["run-own"]
    assert final["failed"] == [1]
    assert calls["dispatch"] == 1
