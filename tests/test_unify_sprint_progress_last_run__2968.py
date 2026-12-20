"""#2968 AC tests: shared snapshot progress selector + newest-run-of-any-kind last run."""
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
sys.path.insert(0, str(ROOT))


@pytest.mark.skipif(not shutil.which("node"), reason="node required")
def test_shared_progress_selector_behavior_node():
    """AC1/2/5a/5b: Plan/Run/pill/Overview selectors return the snapshot, even on mismatch."""
    r = subprocess.run(["node", "--test", "tests/frontend/sprint-progress-2968.test.mjs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


RUNS = [
    {"kind": "dispatch", "status": "done", "started_at": "2026-08-13T10:00:00+00:00"},
    {"kind": "overnight", "status": "failed", "started_at": "2026-12-01T10:00:00+00:00"},
    {"kind": "queue", "status": "running", "started_at": "2026-11-20T10:00:00+00:00"},
]


def test_newest_run_timestamp_mixed_kinds():
    """AC3/5c: newest across kinds/statuses."""
    from routers import counts_service
    assert counts_service.newest_run_timestamp(RUNS) == "2026-12-01T10:00:00+00:00"
    assert counts_service.newest_run_timestamp([]) is None


def test_overview_last_run_not_stale():
    """AC4: newest_run_started_at ignores the stale Aug 13 run when a newer one exists."""
    from routers import overview
    with patch("services.sprint_manager.dispatch_runner.list_sprint_runs", return_value=RUNS):
        assert overview.newest_run_started_at("zealchaiwut/commander") == "2026-12-01T10:00:00+00:00"
