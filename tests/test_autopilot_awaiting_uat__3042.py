"""AC tests for #3042 (in-process, no live HTTP/gh)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from routers import autopilot as api  # noqa: E402
from routers import sprints_service as ss  # noqa: E402
from services.sprint_manager.sprint_planner import (  # noqa: E402
    AWAITING_UAT_STATUS, PENDING_SIGNOFF_STATUS)

REPO = "o/a"


@pytest.fixture
def root(tmp_path):
    with patch("project_resolver.resolve_project_repo", return_value=REPO), \
         patch("project_resolver.resolve_project_path", return_value=tmp_path), \
         patch.object(api, "_repo_root", return_value=tmp_path):
        yield tmp_path


def _srv(root):
    srv = MagicMock()
    srv._project_root_path.return_value = root
    srv._commander_dir.return_value = root / ".commander"
    return srv


def _mark(root, label="sprint-5"):
    api.build_ops(REPO).mark_pending_signoff(label)
    return json.loads((root / ".commander" / "sprints" / f"{label}.json").read_text())


def test_ac1_status_not_planner_pending_signoff(root):
    data = _mark(root)
    assert data["status"] == AWAITING_UAT_STATUS
    assert data["status"] != PENDING_SIGNOFF_STATUS
    assert data["merged_by"] == "autopilot"


def test_ac1_existing_file_status_overwritten_to_awaiting(root):
    d = root / ".commander" / "sprints"
    d.mkdir(parents=True)
    (d / "sprint-5.json").write_text(json.dumps(
        {"label": "sprint-5", "status": PENDING_SIGNOFF_STATUS}))
    assert _mark(root)["status"] == AWAITING_UAT_STATUS


def test_ac2_plan_next_not_blocked_after_autopilot_merge(root):
    _mark(root)
    srv = _srv(root)
    assert ss._pending_signoff_labels(srv, REPO) == []
    assert ss._existing_pending_signoff(srv, REPO) is None

    gc = MagicMock()
    gc.list_milestones.return_value = [{"title": "m", "state": "open"}]
    srv.github_client = gc
    with patch.object(ss, "_server", return_value=srv), \
         patch("services.sprint_manager.sprint_planner.active_milestone",
               return_value={"title": "m"}), \
         patch.object(ss, "_planning_capacity", side_effect=RuntimeError("past-conflict")):
        with pytest.raises(RuntimeError, match="past-conflict"):
            ss.plan_next_sprint(REPO)  # reached planning; no conflict returned


def test_ac2_real_planner_draft_still_conflicts(root):
    d = root / ".commander" / "sprints"
    d.mkdir(parents=True)
    (d / "sprint-9.json").write_text(json.dumps(
        {"label": "sprint-9", "status": PENDING_SIGNOFF_STATUS}))
    srv = _srv(root)
    srv.github_client = MagicMock()
    with patch.object(ss, "_server", return_value=srv), \
         patch("services.sprint_manager.sprint_planner.active_milestone",
               return_value={"title": "m"}):
        res = ss.plan_next_sprint(REPO)
    assert res["status"] == "conflict" and res["existing_label"] == "sprint-9"


def test_ac3_awaiting_state_still_listed_for_screens(root):
    _mark(root)
    d = root / ".commander" / "sprints"
    (d / "sprint-9.json").write_text(json.dumps(
        {"label": "sprint-9", "status": PENDING_SIGNOFF_STATUS}))
    (d / "sprint-1.json").write_text(json.dumps(
        {"label": "sprint-1", "status": "complete"}))
    with patch.object(ss, "_server", return_value=_srv(root)):
        labels = ss.pending_signoff_sprints(REPO)["labels"]
    assert sorted(labels) == ["sprint-5", "sprint-9"]
