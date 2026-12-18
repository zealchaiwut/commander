"""Backend contract for the Run view ticket list (issue #2501). In-process, no live HTTP."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

from services.sprint_manager import dispatch_runner as dr  # noqa: E402


def _save(tmp_path, **kw):
    run = dr.DispatchRun(run_id="r1", sprint_label="sprint-77", tickets=[1, 2, 3],
                         repo="o/r", **{"status": "running", **kw})
    dr.save_run(run, tmp_path)
    return run


def test_ac1_run_state_lists_tickets_in_run_order(tmp_path, monkeypatch):
    monkeypatch.setattr(dr, "_ticket_titles", lambda repo, t: {"3": "c", "1": "a"})
    _save(tmp_path, current_issue=2, current_step="coder")
    s = dr.run_state("r1", tmp_path)
    assert [t["issue"] for t in s["ticket_statuses"]] == [1, 2, 3]
    assert s["ticket_titles"]["1"] == "a"


def test_ac2_step_outcome_carries_duration():
    o = dr.StepOutcome(issue=1, step="coder", ok=True, duration_s=12.5).to_dict()
    assert o["duration_s"] == 12.5


def test_ac5_step_started_at_exposed_for_live_timer(tmp_path, monkeypatch):
    monkeypatch.setattr(dr, "_ticket_titles", lambda r, t: {})
    _save(tmp_path, current_issue=2, current_step="tester",
          step_started_at="2026-01-01T00:00:00+00:00")
    s = dr.run_state("r1", tmp_path)
    assert s["step_started_at"] == "2026-01-01T00:00:00+00:00"
    running = [t for t in s["ticket_statuses"] if t["status"] == "running"]
    assert [t["issue"] for t in running] == [2]


def test_ac3_failed_ticket_status(tmp_path, monkeypatch):
    monkeypatch.setattr(dr, "_ticket_titles", lambda r, t: {})
    _save(tmp_path, status="failed", failed_issue=2, failed_step="tester")
    s = dr.run_state("r1", tmp_path)
    assert {t["issue"]: t["status"] for t in s["ticket_statuses"]}[2] == "failed"
    assert s["failed_step"] == "tester"


def test_titles_lookup_failure_is_empty():
    assert dr._ticket_titles(None, [1]) == {}
    assert dr._ticket_titles("nope/none", []) == {}
