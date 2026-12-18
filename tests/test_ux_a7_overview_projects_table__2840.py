"""#2840 backend behaviour: sidebar status + deploy overview registry (in-process)."""
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))
import routers.sidebar as sb  # noqa: E402
import routers.overview as ov  # noqa: E402


def test_2840_uat_sprint_picks_highest_open_uat_label():
    issues = [
        {"state": "open", "labels": [{"name": "UAT"}, {"name": "sprint-165"}]},
        {"state": "open", "labels": [{"name": "UAT"}, {"name": "sprint-166"}]},
        {"state": "closed", "labels": [{"name": "UAT"}, {"name": "sprint-170"}]},
        {"state": "open", "labels": [{"name": "SIT"}, {"name": "sprint-180"}]},
    ]
    assert ov._uat_sprint(issues) == "sprint-166"
    assert ov._uat_sprint([]) is None


def test_2840_last_sprint_summary_and_duration():
    run = {"status": "completed", "sprint_label": "sprint-5",
           "started_at": "2026-01-01T10:00:00Z", "finished_at": "2026-01-01T11:10:00Z"}
    assert ov._run_duration(run) == 4200
    assert ov._last_sprint_summary([], {**run, "status": "running"}) is None
    s = ov._last_sprint_summary([], run)
    assert s["label"] == "sprint-5" and s["status"] == "done"


def test_2840_sidebar_status_from_mirror():
    projs = [{"repo": "o/a"}, {"repo": "o/b"}]
    mirror = {"o/a": [{"state": "open", "labels": [{"name": "UAT"}]}],
              "o/b": [{"state": "open", "labels": [{"name": "SIT"}]}]}
    with patch("db.get_mirrored_issues", side_effect=lambda r: mirror[r]):
        assert sb._uat_pending_repos(projs) == {"o/a"}
