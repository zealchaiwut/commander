"""AC tests for #3030 autopilot mobile card / overview chip data (in-process, no live HTTP)."""
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from routers import overview as ov  # noqa: E402
from services.sprint_manager import autopilot_runner as ar  # noqa: E402
from services.sprint_manager import autopilot_view as av  # noqa: E402

PROJ = [{"project": "o/a", "sprints": ["sprint-1", "sprint-2"]},
        {"project": "o/b", "sprints": ["sprint-3"]}]


def _run(root, status="running", **kw):
    rec = ar.new_run_record(PROJ, {})
    rec["status"] = status
    rec.update(kw)
    ar.save_run(rec, root)
    return rec


def test_card_data_while_running(tmp_path):
    rec = _run(tmp_path, stop_at="2026-12-23T06:00:00+00:00", est_end="2026-12-23T05:00:00+00:00",
               actions=[{"id": "1"}, {"id": "2"}])
    rec["queues"][0]["sprints"][0]["state"] = "done"
    ar.save_run(rec, tmp_path)
    g = av.global_summary(tmp_path)
    assert g["active"] and g["project_count"] == 2
    assert g["est_end"] == "2026-12-23T05:00:00+00:00"
    assert g["stop_at"] == "2026-12-23T06:00:00+00:00"
    by = {p["project"]: p for p in g["projects"]}
    assert by["o/a"]["done"] == 1 and by["o/a"]["total"] == 2
    assert by["o/b"]["done"] == 0 and by["o/b"]["total"] == 1
    assert g["repairs"] == 2 and g["parked"] == 0 and "current" in g


def test_est_end_falls_back_to_stop_at(tmp_path):
    _run(tmp_path, stop_at="2026-12-23T06:00:00+00:00")
    assert av.global_summary(tmp_path)["est_end"] == "2026-12-23T06:00:00+00:00"


def test_no_card_data_when_idle(tmp_path):
    _run(tmp_path, status="done")
    g = av.global_summary(tmp_path)
    assert g["active"] is False and "projects" not in g


def test_parked_tickets_listed(tmp_path):
    rec = _run(tmp_path, status="done")
    s = rec["queues"][0]["sprints"][0]
    s["failed"] = [7]
    s["detail"] = "tests red"
    ar.save_run(rec, tmp_path)
    got = av.parked_tickets(tmp_path)
    assert got == [{"repo": "o/a", "ticket": 7, "sprint": "sprint-1",
                    "autopilot_id": rec["autopilot_id"], "detail": "tests red"}]
    assert av.parked_tickets(tmp_path / "none") == []


def _failed_row(repo, ticket):
    return ov._row("failed", repo, repo.split("/")[-1], "n", "sprint-1", ticket, "x", "/h", [])


def test_parked_ticket_relabels_existing_failed_row():
    parked = [{"repo": "o/a", "ticket": 7, "sprint": "sprint-1", "autopilot_id": "ap1", "detail": "d"}]
    with patch("services.sprint_manager.autopilot_view.parked_tickets", return_value=parked):
        rows = ov._mark_parked([_failed_row("o/a", 7)])
    assert len(rows) == 1
    assert rows[0]["type"] == "parked" and rows[0]["reason"] == ov.PARKED_REASON
    assert rows[0]["href"] == "/autopilot/ap1"


def test_parked_ticket_added_when_no_failed_row():
    parked = [{"repo": "o/a", "ticket": 9, "sprint": "sprint-1", "autopilot_id": "ap1", "detail": "d"}]
    with patch("services.sprint_manager.autopilot_view.parked_tickets", return_value=parked):
        rows = ov._mark_parked([])
    assert len(rows) == 1 and rows[0]["type"] == "parked" and rows[0]["ticket"] == 9
    assert any(a["type"] == "open_night" for a in rows[0]["actions"])


def test_mark_parked_never_raises():
    base = [_failed_row("o/a", 1)]
    with patch("services.sprint_manager.autopilot_view.parked_tickets", side_effect=RuntimeError("x")):
        assert ov._mark_parked(list(base)) == base
