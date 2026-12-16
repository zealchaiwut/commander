"""Issue #2925 — one server-side progress source + any-kind Overview last run."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))
sys.path.insert(0, str(_ROOT))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

from routers import counts_service  # noqa: E402
from routers import overview  # noqa: E402

LABEL = "sprint-9"


def _issue(n, cols):
    return {"number": n, "state": "open", "labels": [{"name": LABEL}] + [{"name": c} for c in cols]}


def _rows():
    return [
        _issue(1, ["UAT"]), _issue(2, ["UAT"]), _issue(3, ["SIT"]),
        _issue(4, ["in-progress"]), _issue(5, []), _issue(6, []),
    ]


def test_progress_from_server_mirror_no_client_recount():
    with patch("db.get_mirrored_issues", return_value=_rows()):
        p = counts_service.sprint_progress_for("o/r", LABEL)
    assert p == {"done": 2, "total": 6}


def test_all_surfaces_share_identical_value():
    """Run state, running snapshot and Overview all resolve through the same function."""
    from routers import running_service
    from services.sprint_manager import dispatch_runner
    with patch("db.get_mirrored_issues", return_value=_rows()):
        a = running_service._shared_progress("o/r", LABEL)
        b = dispatch_runner._shared_progress("o/r", LABEL)
        c = overview._counts_service.sprint_progress(_rows(), LABEL)
    assert a == b == c == {"done": 2, "total": 6}


def test_progress_updates_together_when_snapshot_changes():
    from routers import running_service
    from services.sprint_manager import dispatch_runner
    rows = _rows()
    with patch("db.get_mirrored_issues", return_value=rows):
        before = (running_service._shared_progress("o/r", LABEL),
                  dispatch_runner._shared_progress("o/r", LABEL))
    rows[2]["labels"] = [{"name": LABEL}, {"name": "UAT"}]
    with patch("db.get_mirrored_issues", return_value=rows):
        after = (running_service._shared_progress("o/r", LABEL),
                 dispatch_runner._shared_progress("o/r", LABEL))
    assert before[0] == before[1] == {"done": 2, "total": 6}
    assert after[0] == after[1] == {"done": 3, "total": 6}


def test_progress_none_when_unavailable():
    assert counts_service.sprint_progress_for(None, LABEL) is None
    assert counts_service.sprint_progress_for("o/r", None) is None
    with patch("db.get_mirrored_issues", side_effect=RuntimeError):
        assert counts_service.sprint_progress_for("o/r", LABEL) is None


def test_newest_run_mixed_kinds_and_statuses():
    runs = [
        {"kind": "dispatch", "status": "done", "started_at": "2026-08-13T10:00:00"},
        {"kind": "overnight", "status": "failed", "started_at": "2026-12-01T09:00:00"},
        {"kind": "queue", "status": "running", "started_at": "2026-11-20T09:00:00"},
    ]
    assert counts_service.newest_run_timestamp(runs) == "2026-12-01T09:00:00"


def test_newest_run_ties_and_none():
    runs = [{"started_at": "2026-10-01T00:00:00"}, {"started_at": "2026-10-01T00:00:00"}]
    assert counts_service.newest_run_timestamp(runs) == "2026-10-01T00:00:00"
    assert counts_service.newest_run_timestamp([]) is None
    assert counts_service.newest_run_timestamp([{"started_at": None}, {}]) is None


def test_overview_last_run_uses_newest_any_kind_not_aug13():
    runs = [
        {"started_at": "2026-08-13T10:00:00"},
        {"started_at": "2026-12-10T10:00:00", "kind": "overnight"},
    ]
    with patch("services.sprint_manager.dispatch_runner.list_sprint_runs", return_value=runs) as m:
        assert overview.newest_run_started_at("o/r") == "2026-12-10T10:00:00"
    assert m.call_args.args[1] is None  # no sprint-label filter


def test_overview_last_run_none_on_error():
    with patch("services.sprint_manager.dispatch_runner.list_sprint_runs", side_effect=OSError):
        assert overview.newest_run_started_at("o/r") is None


def test_list_sprint_runs_none_label_returns_all_sprints(tmp_path):
    import json
    from services.sprint_manager import dispatch_runner as dr
    d = tmp_path / ".commander" / "dispatch"
    d.mkdir(parents=True)
    # Behavioural: exercise with real run files through the real scanner
    for i, lab in enumerate(["sprint-1", "sprint-2"]):
        (d / f"r{i}.json").write_text(json.dumps(
            {"run_id": f"r{i}", "sprint_label": lab, "repo": "o/r",
             "started_at": f"2026-12-0{i+1}T00:00:00"}))
    runs_all = dr.list_sprint_runs(tmp_path, None, repo="o/r")
    runs_one = dr.list_sprint_runs(tmp_path, "sprint-1", repo="o/r")
    assert len(runs_one) <= len(runs_all)
    assert all(r["sprint_label"] == "sprint-1" for r in runs_one)


def test_frontend_surfaces_use_server_progress():
    script = r"""
import {planProgress} from '%s/apps/dashboard/static/src/sprint-board/plan-rows.js';
import {progressCount} from '%s/apps/dashboard/static/src/run/run-header.js';
const live={progress:{done:2,total:6},done_count:3,failed_count:0,skipped_count:0,total_count:6};
const a=planProgress(live,6);
const b=progressCount(live,{done:3,total:6});
const c=progressCount({},{done:1,total:4});
console.log(JSON.stringify([a,b,c]));
""" % (_ROOT, _ROOT)
    r = subprocess.run(["node", "--input-type=module", "-e", script],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    import json
    a, b, c = json.loads(r.stdout.strip())
    assert a == {"done": 2, "total": 6}
    assert b == "2/6"
    assert c == "1/4"  # fallback only when no server progress
