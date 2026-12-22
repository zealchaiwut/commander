"""AC tests for #3048 (in-process, no live HTTP/gh). Run selection is NOT mocked."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from routers import autopilot as api  # noqa: E402
from services.sprint_manager import autopilot_runner as ar  # noqa: E402
from services.sprint_manager import dispatch_runner as dr  # noqa: E402
from services.sprint_manager.complete_after_dispatch import complete_after_dispatch  # noqa: E402

REPO = "o/a"
LABEL = "sprint-1"


def _write(tmp_path, run_id, status, pr=None, finished="2026-01-01T00:00:00"):
    run = {"run_id": run_id, "repo": REPO, "sprint_label": LABEL, "tickets": [1],
           "status": status, "finished_at": finished,
           "sprint_branch": "sprint/sprint-1" if pr else None, "sprint_pr_number": pr}
    path = dr.run_path(run_id, tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run))


def _ops(tmp_path):
    with patch("project_resolver.resolve_project_repo", side_effect=lambda p: p), \
         patch.object(api, "_repo_root", return_value=tmp_path):
        return api.build_ops(REPO)


def _runner_ops(wrap_up, merge, run_id):
    return ar.AutopilotOps(
        active_run=lambda: None, wait_run=lambda r: {"ok": True, "failed": []},
        readiness=lambda s: {"ready": True}, preflight_fix=lambda s: {"ok": True},
        open_tickets=lambda s: [1],
        dispatch=lambda s, t: {"run_id": run_id, "ok": True, "failed": []},
        wrap_up=wrap_up, merge=merge, wait_slot=lambda w, a: None)


def test_ac1_runner_passes_current_run_id_to_wrap_up_and_merge(tmp_path):
    seen = []
    ops = _runner_ops(lambda s, rid: (seen.append(("wrap", rid)) or {"ok": True}),
                      lambda s, rid: (seen.append(("merge", rid)) or {"ok": True}), "run-cur")
    rec = ar.new_run_record([{"project": REPO, "sprints": [LABEL]}], {"max_sprints_per_queue": 10})
    ar.execute_autopilot(rec, lambda p: ops, repo_root=tmp_path)
    assert seen == [("wrap", "run-cur"), ("merge", "run-cur")]


def test_ac1_wrap_up_requires_current_run_done_with_own_pr(tmp_path):
    _write(tmp_path, "good", "done", pr=7)
    _write(tmp_path, "nopr", "done", pr=None)
    _write(tmp_path, "failed", "failed", pr=8)
    ops = _ops(tmp_path)
    with patch.object(api, "_repo_root", return_value=tmp_path):
        assert ops.wrap_up(LABEL, "good")["ok"] is True
        assert ops.wrap_up(LABEL, "nopr")["ok"] is False
        assert ops.wrap_up(LABEL, "failed")["ok"] is False
        assert ops.wrap_up(LABEL, "missing")["ok"] is False


def test_ac2_ac3_failed_new_run_does_not_merge_earlier_open_pr(tmp_path):
    # Earlier run left an open PR; the new run failed the gate (no PR).
    _write(tmp_path, "old", "done", pr=42, finished="2026-01-01T00:00:00")
    _write(tmp_path, "new", "failed", pr=None, finished="2026-01-02T00:00:00")
    base = _ops(tmp_path)
    merged = []

    def wrap(s, rid):
        with patch.object(api, "_repo_root", return_value=tmp_path):
            return base.wrap_up(s, rid)

    ops = _runner_ops(wrap, lambda s, rid: (merged.append(rid) or {"ok": True}), "new")
    rec = ar.new_run_record([{"project": REPO, "sprints": [LABEL]}], {"max_sprints_per_queue": 10})
    out = ar.execute_autopilot(rec, lambda p: ops, repo_root=tmp_path)
    assert merged == []
    sprint = json.dumps(out)
    assert '"failed"' in sprint

    # The merge op itself also refuses (real run selection, gh never called).
    calls = []
    with patch.object(api, "_repo_root", return_value=tmp_path), \
         patch("project_resolver.resolve_project_path", return_value=str(tmp_path)), \
         patch("subprocess.run", side_effect=lambda *a, **k: calls.append(a)):
        assert base.merge(LABEL, "new") == {"ok": False}
    assert not [c for c in calls if "merge" in c[0]]


def test_ac2_current_run_pr_selected_over_newer_other_run(tmp_path):
    _write(tmp_path, "old", "done", pr=42, finished="2026-01-03T00:00:00")
    _write(tmp_path, "cur", "done", pr=43, finished="2026-01-02T00:00:00")
    res = complete_after_dispatch(project_root=tmp_path, sprint_label=LABEL, repo=REPO,
                                  preview=True, run_id="cur")
    assert res["ok"] and "43" in json.dumps(res["sprint_pr"])


def test_ac4_manual_complete_without_run_id_unchanged(tmp_path):
    _write(tmp_path, "old", "done", pr=42, finished="2026-01-01T00:00:00")
    _write(tmp_path, "newer", "done", pr=43, finished="2026-01-02T00:00:00")
    res = complete_after_dispatch(project_root=tmp_path, sprint_label=LABEL, repo=REPO, preview=True)
    assert res["ok"] and "43" in json.dumps(res["sprint_pr"])
    res2 = complete_after_dispatch(project_root=tmp_path, sprint_label=LABEL, repo=REPO,
                                   preview=True, run_id="nonexistent")
    assert res2["ok"] is False
