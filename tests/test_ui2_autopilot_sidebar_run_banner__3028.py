"""AC tests for #3028 autopilot sidebar/banner data (in-process, no live HTTP)."""
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from routers import status as status_router  # noqa: E402
from services.sprint_manager import autopilot_runner as ar  # noqa: E402
from services.sprint_manager import autopilot_view as av  # noqa: E402

PROJ = [{"project": "o/a", "sprints": ["sprint-1", "sprint-2", "sprint-3"]}]


def _run(root, status="running", **kw):
    rec = ar.new_run_record(PROJ, {})
    rec["status"] = status
    rec.update(kw)
    ar.save_run(rec, root)
    return rec


def test_sidebar_hidden_when_never_run(tmp_path):
    g = av.global_summary(tmp_path)
    assert g["ever_run"] is False and g["active"] is False


def test_sidebar_no_chip_data_when_idle_but_ever_run(tmp_path):
    _run(tmp_path, status="done")
    g = av.global_summary(tmp_path)
    assert g["ever_run"] is True and g["active"] is False and g["stop_at"] is None


def test_sidebar_chip_data_while_running(tmp_path):
    rec = _run(tmp_path, stop_at="2026-12-23T06:00:00+00:00")
    g = av.global_summary(tmp_path)
    assert g["active"] and g["autopilot_id"] == rec["autopilot_id"]
    assert g["stop_at"] == "2026-12-23T06:00:00+00:00" and g["status"] == "running"


def test_banner_summary_position_last_merge_repairs(tmp_path):
    rec = _run(tmp_path, actions=[{"id": "1"}, {"id": "2"}])
    q = rec["queues"][0]
    q["sprints"][0]["state"] = "done"
    q["sprints"][0]["merged_at"] = "2026-12-23T01:00:00+00:00"
    q["sprints"][1]["state"] = "running"
    ar.save_run(rec, tmp_path)
    s = av.project_summary(tmp_path)["o/a"]
    assert s["position"]["x"] == 2 and s["position"]["y"] == 3
    assert s["last_merge"] == {"sprint": "sprint-1", "at": "2026-12-23T01:00:00+00:00"}
    assert s["repairs"] == 2 and s["sprint"] == "sprint-2"


def test_banner_shows_stopping_after_stop_flag(tmp_path):
    rec = _run(tmp_path)
    ar.stop_flag_path(rec["autopilot_id"], tmp_path).parent.mkdir(parents=True, exist_ok=True)
    ar.stop_flag_path(rec["autopilot_id"], tmp_path).write_text("1")
    assert av.project_summary(tmp_path)["o/a"]["status"] == "stopping"
    assert av.global_summary(tmp_path)["status"] == "stopping"


def test_no_summary_without_active_run(tmp_path):
    _run(tmp_path, status="done")
    assert av.project_summary(tmp_path) == {}


def test_status_endpoint_exposes_global_autopilot(tmp_path):
    _run(tmp_path)
    with patch("routers.sprints._commander_repo_root", return_value=tmp_path):
        out = status_router._global_autopilot()
    assert out["active"] is True
    with patch("routers.sprints._commander_repo_root", side_effect=RuntimeError):
        assert status_router._global_autopilot() is None
