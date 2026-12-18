"""Tests for #2836: one derived display_state per sprint (in-process, no live HTTP)."""
from __future__ import annotations

from test_ux_a1_history_api_order__2834 import _load_svc, _db, P  # noqa: F401
import db


def _issue(n, done=True):
    return {"number": n, "state": "merged" if done else "open",
            "agent_status": "completed" if done else "failed"}


def _rec(label, lifecycle, issues, failed=()):
    return {"label": label, "lifecycle_state": lifecycle, "issues": list(issues),
            "failed_tickets": [{"ticket_id": t, "reason": "x"} for t in failed]}


def _apply(recs, ran):
    svc = _load_svc()
    svc._apply_display_state(recs, recs, ran)
    return {r["label"]: r for r in recs}


def test_ac1_completed_with_unresolved_failures_not_completed():
    r = _rec("sprint-1020", "completed", [_issue(1), _issue(2, False), _issue(3, False)], failed=[2, 3])
    out = _apply([r], {"sprint-1020": {1, 2, 3}})
    assert out["sprint-1020"]["display_state"] in ("failed", "partial")
    assert len(out["sprint-1020"]["failed_tickets"]) == 2


def test_ac2_parent_all_failures_resolved_in_children_is_completed():
    ids = list(range(2255, 2261))
    parent = _rec("sprint-1024", "completed", [_issue(2254)], failed=ids)
    c1 = _rec("sprint-1024.1", "completed", [_issue(i) for i in ids[:3]])
    c2 = _rec("sprint-1024.2", "completed", [_issue(i) for i in ids[3:]])
    ran = {"sprint-1024": {2254, *ids}, "sprint-1024.1": set(ids[:3]), "sprint-1024.2": set(ids[3:])}
    out = _apply([parent, c1, c2], ran)
    p = out["sprint-1024"]
    assert p["display_state"] == "completed"
    assert p["counts"]["moved"] == 6
    assert p["counts"]["done"] == 1 and p["counts"]["total"] == 1
    assert p["failed_tickets"] == []
    assert p["display_note"]
    assert out["sprint-1024.1"]["display_state"] == "completed"


def test_ac3_needs_rework_maps_to_failed():
    r = _rec("sprint-1025", "needs_rework", [_issue(1, False)])
    out = _apply([r], {"sprint-1025": {1}})
    assert out["sprint-1025"]["display_state"] == "failed"


def test_ac4_api_returns_display_state_for_every_sprint(tmp_path):
    svc = _load_svc()
    d = tmp_path / "sprints"
    d.mkdir()
    for n in (1, 2, 3):
        db.record_sprint_start(f"sprint-{n}", project=P)
    res = svc.get_sprint_history(sprints_dir=d, project=P, limit=20)
    valid = {"running", "needs_signoff", "ready_to_merge", "failed", "partial", "completed", "deleted"}
    assert res["sprints"]
    for s in res["sprints"]:
        assert s.get("display_state") in valid
