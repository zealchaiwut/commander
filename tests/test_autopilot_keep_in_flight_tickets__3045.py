"""AC tests for #3045 (in-process, no live HTTP/gh)."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from routers import autopilot as api  # noqa: E402
from services.sprint_manager import dispatch_runner as dr  # noqa: E402

REPO = "o/a"


def _wait(tmp_path, run):
    path = dr.run_path(run["run_id"], tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run))
    with patch("project_resolver.resolve_project_repo", side_effect=lambda p: p), \
         patch.object(api, "_repo_root", return_value=tmp_path), \
         patch.object(dr, "_shared_progress", return_value={}), \
         patch.object(dr, "_ticket_titles", return_value={}), \
         patch.object(dr, "_ticket_sizes", return_value={}), \
         patch("time.sleep", side_effect=AssertionError("must not poll")):
        ops = api.build_ops(REPO)
        return ops.wait_run(run["run_id"])


def _run(**kw):
    base = {"run_id": "r1", "repo": REPO, "sprint_label": "sprint-1",
            "tickets": [1, 2, 3], "status": "interrupted", "outcomes": [
                {"issue": 1, "step": "tester", "ok": True}],
            "current_issue": 2, "failed_tickets": [], "skipped": []}
    base.update(kw)
    return base


def test_ac1_interrupted_run_with_in_progress_ticket_reproduced(tmp_path):
    run = _run()
    state = None
    path = dr.run_path("r1", tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run))
    with patch.object(dr, "_shared_progress", return_value={}), \
         patch.object(dr, "_ticket_titles", return_value={}), \
         patch.object(dr, "_ticket_sizes", return_value={}):
        state = dr.run_state("r1", tmp_path)
    st = {t["issue"]: t["status"] for t in state["ticket_statuses"]}
    assert st[1] == "done"
    assert st[2] in ("queued", "running")  # in-flight ticket not finished


def test_ac2_unfinished_tickets_reported_on_resume(tmp_path):
    res = _wait(tmp_path, _run())
    assert 2 in res["failed"] and 3 in res["failed"]
    assert 1 not in res["failed"]
    assert res["ok"] is False


def test_ac2_done_run_unaffected(tmp_path):
    res = _wait(tmp_path, _run(status="done", outcomes=[
        {"issue": i, "step": "tester", "ok": True} for i in (1, 2, 3)]))
    assert res == {"ok": True, "failed": []}


def test_ac2_no_duplicates_with_existing_failed(tmp_path):
    res = _wait(tmp_path, _run(failed_tickets=[2]))
    assert sorted(res["failed"]) == [2, 3]
