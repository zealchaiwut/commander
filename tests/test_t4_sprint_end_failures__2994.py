"""Issue #2994 — wrap-up/full_suite failures belong to the sprint, not a ticket. No live HTTP."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import services.sprint_manager.dispatch_runner as dr  # noqa: E402
from services.sprint_manager.dispatch_runner import DispatchRun, execute_run  # noqa: E402

GATE_MSG = (
    "Baseline-delta check REFUSED this merge: new failures\n"
    "Failing now: 12. Baseline: 9.\n\n"
    "Tests failing that were not failing in the baseline:\n"
    "  - tests/test_a.py::test_one\n"
    "  - tests/test_b.py::test_two\n"
    "  - tests/test_c.py::test_three\n"
    " (gate log: /tmp/gate-r2994.log)"
)


def _refused_run(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMANDER_REVIEW_SOFT_FAIL", "1")
    monkeypatch.setattr(dr, "reviewer_env", lambda repo: {})
    monkeypatch.setattr(dr, "_gate_sprint_pr", lambda **kw: (False, GATE_MSG))
    monkeypatch.setattr(dr.subprocess, "run",
                        lambda a, **k: subprocess.CompletedProcess(a, 0, "", ""))
    r = DispatchRun(run_id="r2994", sprint_label="sprint-1", tickets=[1, 2],
                    repo="owner/repo", sprint_branch="sprint/sprint-1")
    return execute_run(r, repo_root=tmp_path, cwd=tmp_path,
                       spawn=lambda *a, **k: (True, "ok"), verify=None)


def test_ac1_full_suite_failure_is_sprint_level(tmp_path, monkeypatch):
    run = _refused_run(tmp_path, monkeypatch)
    assert run.status == "failed" and run.failed_step == "full_suite"
    assert run.failed_issue is None
    assert run.sprint_failure == {
        "step": "full_suite", "message": "Full suite: 3 new failures",
        "log_path": "/tmp/gate-r2994.log"}
    persisted = dr.load_run("r2994", tmp_path)
    assert persisted["sprint_failure"]["message"] == "Full suite: 3 new failures"
    assert persisted["failed_issue"] is None
    assert dr.dispatch_live_fields(persisted)["sprint_failure"]["log_path"] == "/tmp/gate-r2994.log"


def test_ac4_failures_surface_lists_it_once_as_sprint_failure(tmp_path, monkeypatch):
    _refused_run(tmp_path, monkeypatch)
    from routers import status_projects as sp
    out = sp._sprint_failures("owner/repo", tmp_path)
    assert len(out) == 1
    f = out[0]
    assert f["kind"] == "sprint" and f["issue"] is None and f["sprint"] == "sprint-1"
    assert f["reason"] == "Full suite: 3 new failures" and f["log_path"] == "/tmp/gate-r2994.log"


def test_ac4_needs_attention_failed_contains_it_once(tmp_path, monkeypatch):
    _refused_run(tmp_path, monkeypatch)
    import db
    from routers import status_projects as sp, brief_service as bs
    monkeypatch.setattr(db, "get_mirrored_issues", lambda *a, **k: [])
    monkeypatch.setattr(bs, "_sprints_in_state", lambda *a, **k: [])
    monkeypatch.setattr(sp, "_stalled_runs", lambda *a, **k: [])
    na = sp._needs_attention("owner/repo", tmp_path)
    sprint = [f for f in na["failed"] if f.get("kind") == "sprint"]
    assert len(sprint) == 1 and len(na["failed"]) == 1


def test_sprint_log_endpoint_serves_log(tmp_path, monkeypatch):
    from fastapi import HTTPException
    from routers import sprints
    log = tmp_path / "gate.log"
    log.write_text("l1\nl2\nl3\n")
    monkeypatch.setattr(sprints, "_commander_repo_root", lambda: tmp_path)
    monkeypatch.setattr(dr, "load_run", lambda rid, root: {"sprint_failure": {"log_path": str(log)}})
    assert sprints.get_dispatch_sprint_log("x", tail=2).body.decode() == "l2\nl3\n"
    monkeypatch.setattr(dr, "load_run", lambda rid, root: {"sprint_failure": None})
    try:
        sprints.get_dispatch_sprint_log("x")
        assert False, "expected 404"
    except HTTPException as e:
        assert e.status_code == 404
