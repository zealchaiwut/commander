"""AC tests for #3016 morning report + notifications (in-process, no live HTTP)."""
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from routers import autopilot as api  # noqa: E402
from services.sprint_manager import autopilot_runner as ar  # noqa: E402
from services.sprint_manager import autopilot_view as av  # noqa: E402
from services.sprint_manager.autopilot_runner import AutopilotOps  # noqa: E402


def _ops(failed=None, needs_human=None, tickets=(1, 2), merged=None):
    res = {"run_id": "r", "ok": True, "failed": failed or []}
    if needs_human:
        res["needs_human"] = needs_human
    kw = {}
    return AutopilotOps(
        active_run=lambda: None, wait_run=lambda r: {"ok": True, "failed": []},
        readiness=lambda s: {"ready": True}, preflight_fix=lambda s: {"ok": True},
        open_tickets=lambda s: list(tickets), dispatch=lambda s, t: res,
        wrap_up=lambda s: {"ok": True}, merge=lambda s: {"ok": True},
        wait_slot=lambda w, a: None, **kw)


@pytest.fixture
def sink(monkeypatch):
    msgs = []
    monkeypatch.setattr(ar, "notify_sink", lambda t, b, l: msgs.append((t, b, l)))
    return msgs


def _run(tmp_path, ops, policy=None, sprints=("sprint-1",)):
    rec = ar.new_run_record([{"project": "o/a", "sprints": list(sprints)}], policy or {})
    ar.execute_autopilot(rec, lambda p: ops, repo_root=tmp_path)
    return rec


def test_ac1_report_header_sentence_figures_sections(tmp_path):
    rec = _run(tmp_path, _ops())
    rec["queues"][0]["sprints"][0].update(pr="https://x/pull/9", merged=[1, 2], tickets=[1, 2])
    rec["actions"] = [{"project": "o/a", "action": "quarantine_test", "test": "t_a",
                       "proof": "http://p/1"}, {"project": "o/a", "action": "retry"}]
    md = av.render_report(rec, tmp_path)
    assert "Finished " in md and "every queue empty" in md
    assert "1 of 1 sprints merged into develop" in md
    assert "2 of 2 tickets merged" in md and "waiting for your UAT sign-off" in md
    assert "| Sprints merged | Tickets merged | Parked | Repairs | Duration and usage |" in md
    assert "https://x/pull/9" in md
    assert f"/api/autopilot/{rec['autopilot_id']}/actions" in md
    assert "t_a" in md and "http://p/1" in md
    assert "Waiting For UAT Sign-Off" in md


def test_ac1_parked_with_reason_and_stop_reasons(tmp_path):
    rec = _run(tmp_path, _ops(failed=[2]))
    s = rec["queues"][0]["sprints"][0]
    s["detail"] = "tests red"
    md = av.render_report(rec, tmp_path)
    assert "#2 (sprint-1): tests red" in md
    rec["queues"][0]["stop_reason"] = "stop_at"
    assert av._stop_text(rec) == "stop time"
    rec["queues"][0]["stop_reason"] = "usage_pause"
    assert av._stop_text(rec) == "usage 90%"
    rec["queues"][0]["stop_reason"] = "boom"
    assert av._stop_text(rec) == "queue stopped: boom"
    rec["status"] = "stopped"
    assert av._stop_text(rec) == "stopped by you"


def test_ac2_morning_report_notified_once_with_link(tmp_path, sink, monkeypatch):
    monkeypatch.setenv("COMMANDER_PUBLIC_URL", "http://h:1")
    rec = _run(tmp_path, _ops(), sprints=("sprint-1", "sprint-2"))
    reports = [m for m in sink if "morning report" in m[0].lower()]
    assert len(reports) == 1
    assert reports[0][2] == f"http://h:1/autopilot/{rec['autopilot_id']}"
    assert len(sink) == 1  # clean run: nothing else, no per-ticket messages


def test_ac2_parked_and_needs_human_one_message_per_sprint(tmp_path, sink):
    _run(tmp_path, _ops(failed=[1, 2], needs_human=[3]))
    parked = [m for m in sink if m[0].startswith("Ticket parked")]
    human = [m for m in sink if m[0].startswith("Needs you")]
    assert len(parked) == 1 and "#1" in parked[0][1] and "#2" in parked[0][1]
    assert len(human) == 1


def test_ac2_queue_stop_notifies(tmp_path, sink):
    ops = _ops()
    ops = AutopilotOps(**{**ops.__dict__, "readiness": lambda s: {"ready": False}})
    _run(tmp_path, ops)
    assert any(m[0].startswith("Queue stopped") for m in sink)


def test_ac2_notify_flag_off_suppresses(tmp_path, sink):
    _run(tmp_path, _ops(failed=[1]), policy={"notify": {"parked": False, "morning_report": False}})
    assert not [m for m in sink if m[0].startswith("Ticket parked") or "morning" in m[0].lower()]


def test_ac2_sink_failure_does_not_break_run(tmp_path, monkeypatch):
    def boom(*a):
        raise RuntimeError("ntfy down")
    monkeypatch.setattr(ar, "notify_sink", boom)
    rec = _run(tmp_path, _ops())
    assert rec["status"] == "done"


def test_ac3_report_endpoint(tmp_path):
    rec = ar.new_run_record([{"project": "o/a", "sprints": ["sprint-1"]}], {})
    ar.save_run(rec, tmp_path)
    app = FastAPI()
    app.include_router(api.router)
    with patch.object(api, "_repo_root", return_value=tmp_path):
        c = TestClient(app)
        r = c.get(f"/api/autopilot/{rec['autopilot_id']}/report")
        assert r.status_code == 200
        assert r.json()["markdown"].startswith("## Autopilot Report")
        assert c.get("/api/autopilot/nope/report").status_code == 404
