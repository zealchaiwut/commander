"""Behavioural tests for #3011 autopilot policy."""
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "apps" / "dashboard"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from services.sprint_manager import autopilot_policy as ap  # noqa: E402
from routers.autopilot import router  # noqa: E402

GS = "services.sprint_manager.settings_repo.get_setting"


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    with patch(GS, return_value={}):
        yield TestClient(app)


def test_ac1_defaults(client):
    d = client.get("/api/autopilot/defaults").json()
    assert d["stop_at"] == "07:00" and d["finish_current_step"] is True
    assert (d["max_sprints_per_queue"], d["max_attempts_per_ticket"],
            d["max_quarantines_per_queue"], d["max_reverts_per_sprint"]) == (10, 3, 20, 2)
    assert d["usage_pause_pct"] == 90
    assert d["repairs"] == {"L0": True, "L1": True, "L2": True, "L3_fixer": True}
    f = d["fixer"]
    assert f["max_attempts_per_failure"] == 1 and f["max_changed_lines"] == 200
    assert f["may_edit"] == ["src", "tests_broken_by_ticket"]
    assert f["must_not_edit"] == ["other_tests", "acceptance_criteria", ".github",
                                  "requirements*", "pyproject deps"]
    assert d["signoff_mode"] == "morning" and d["deploy_uat"] is False
    assert d["notify"] == {"stop": True, "parked": True, "needs_human": True,
                           "morning_report": True, "per_ticket": False}


def test_ac1_signoff_mode_only_morning(client):
    r = client.post("/api/autopilot/policy/validate", json={"policy": {"signoff_mode": "auto"}})
    assert r.status_code == 422


def test_ac2_stored_defaults_and_run_override():
    with patch(GS, return_value={"max_sprints_per_queue": 4, "repairs": {"L2": False}}):
        assert ap.get_global_defaults().max_sprints_per_queue == 4
        p = ap.build_policy({"max_attempts_per_ticket": 5})
        assert p.max_sprints_per_queue == 4 and p.max_attempts_per_ticket == 5
        assert p.repairs.L2 is False and p.repairs.L0 is True


def test_ac2_unknown_field_422(client):
    r = client.post("/api/autopilot/policy/validate", json={"policy": {"bogus": 1}})
    assert r.status_code == 422
    assert any("bogus" in e["field"] for e in r.json()["detail"])
    r = client.post("/api/autopilot/policy/validate", json={"policy": {"fixer": {"nope": 1}}})
    assert r.status_code == 422


@pytest.mark.parametrize("field", ["max_sprints_per_queue", "max_attempts_per_ticket",
                                   "max_quarantines_per_queue", "max_reverts_per_sprint",
                                   "usage_pause_pct"])
@pytest.mark.parametrize("val", [0, -1])
def test_ac3_nonpositive_limits_name_field(client, field, val):
    r = client.post("/api/autopilot/policy/validate", json={"policy": {field: val}})
    assert r.status_code == 422
    assert any(e["field"] == field for e in r.json()["detail"])


def test_ac3_nested_limit_field_named(client):
    r = client.post("/api/autopilot/policy/validate",
                    json={"policy": {"fixer": {"max_changed_lines": 0}}})
    assert r.status_code == 422
    assert any(e["field"] == "fixer.max_changed_lines" for e in r.json()["detail"])


def test_ac3_bad_stop_at_names_field(client):
    r = client.post("/api/autopilot/policy/validate", json={"policy": {"stop_at": "25:99"}})
    assert r.status_code == 422
    assert any(e["field"] == "stop_at" for e in r.json()["detail"])


def test_ac3_stop_at_passed_means_tomorrow(client):
    tz = ZoneInfo("Asia/Bangkok")
    now = datetime(2026, 12, 22, 10, 0, tzinfo=tz)
    r = ap.resolve_stop_at("07:00", now)
    assert (r.year, r.month, r.day, r.hour) == (2026, 12, 23, 7)
    r2 = ap.resolve_stop_at("23:00", now)
    assert r2.day == 22
    # endpoint accepts a passed time (no error)
    assert client.post("/api/autopilot/policy/validate",
                       json={"policy": {"stop_at": "00:01"}}).status_code == 200


def test_uat2_attempts_zero_422(client):
    r = client.post("/api/autopilot/policy/validate",
                    json={"policy": {"max_attempts_per_ticket": 0}})
    assert r.status_code == 422
    assert "max_attempts_per_ticket" in str(r.json())
