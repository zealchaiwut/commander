"""Issue #2487 - token usage by provider (subscription vs ICA) with budgets."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


@pytest.fixture()
def client():
    import db
    import server as srv
    from fastapi.testclient import TestClient

    db.init_db()
    with db.get_conn() as c:
        c.execute("DELETE FROM token_usage")
        c.commit()
    yield TestClient(srv.app)
    with db.get_conn() as c:
        c.execute("DELETE FROM token_usage")
        c.commit()


def _seed(project, inp, out, profile=None, role="coder", age=timedelta(minutes=1),
          cr=0, cw=0, provider="subscription"):
    """``provider`` is recorded at call time (#3104); None = a row from before that."""
    import db
    ts = (datetime.now(timezone.utc) - age).strftime("%Y-%m-%dT%H:%M:%SZ")
    with db.get_conn() as c:
        c.execute(
            "INSERT INTO token_usage (session_id, project, input_tokens, output_tokens,"
            " recorded_at, agent_role, model_name, cache_read_tokens, cache_write_tokens,"
            " ccproxy_profile, provider) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            ("s", project, inp, out, ts, role, "m", cr, cw, profile, provider))
        c.commit()


def _budgets(value):
    return patch("routers.usage._settings_repo.get_setting",
                 return_value={"usage_budgets": value} if value is not None else {})


def test_ac1_shape_and_fields(client):
    _seed("o/r", 10, 5, cr=3, cw=2)
    with _budgets(None):
        r = client.get("/api/usage/summary?window=5h")
    assert r.status_code == 200
    j = r.json()
    assert {"subscription", "ica"} <= set(j["providers"]) <= {"subscription", "ica", "unknown"}
    sub = j["providers"]["subscription"]
    for k in ("input", "output", "cache_read", "cache_write", "total", "calls",
              "budget_tokens", "pct", "window"):
        assert k in sub
    assert (sub["input"], sub["output"], sub["cache_read"], sub["cache_write"]) == (10, 5, 3, 2)
    assert sub["total"] == 20 and sub["calls"] == 1 and sub["window"] == "5h"
    assert isinstance(j["by_role"], list) and j["by_role"]
    assert isinstance(j["by_project"], list) and j["by_project"]


def test_ac1_windows_filter_rows(client):
    _seed("o/r", 100, 0, age=timedelta(hours=6))
    _seed("o/r", 7, 0, age=timedelta(minutes=1))
    with _budgets(None):
        five = client.get("/api/usage/summary?window=5h").json()
        d7 = client.get("/api/usage/summary?window=7d").json()
    assert five["providers"]["subscription"]["total"] == 7
    assert d7["providers"]["subscription"]["total"] == 107


def test_ac1_today_starts_midnight_bangkok():
    from routers.usage import window_start
    now = datetime(2026, 12, 7, 20, 0, tzinfo=timezone.utc)  # 03:00 Dec 8 Bangkok
    assert window_start("today", now) == datetime(2026, 12, 7, 17, 0, tzinfo=timezone.utc)
    now = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)  # 17:00 Dec 7 Bangkok
    assert window_start("today", now) == datetime(2026, 12, 6, 17, 0, tzinfo=timezone.utc)


def test_ac2_ica_vs_subscription_classification(client):
    _seed("o/r", 100, 0, provider="ica")
    _seed("o/r", 7, 0, provider="subscription")
    # rows from before #3104: ica only when a profile was stored, otherwise unknown, never guessed
    _seed("o/r", 1000, 0, profile="ica-prof", provider=None)
    _seed("o/r", 1, 0, profile="", provider=None)
    _seed("o/r", 2, 0, profile=None, provider=None)
    _seed("o/r", 4, 0, profile="   ", provider=None)
    with _budgets(None):
        j = client.get("/api/usage/summary?window=5h").json()
    assert j["providers"]["ica"]["total"] == 1100 and j["providers"]["ica"]["calls"] == 2
    assert j["providers"]["subscription"]["total"] == 7
    assert j["providers"]["subscription"]["calls"] == 1
    assert j["providers"]["unknown"]["total"] == 7
    assert j["providers"]["unknown"]["calls"] == 3


def test_ac3_pct_null_without_budget(client):
    _seed("o/r", 50, 0)
    with _budgets(None):
        j = client.get("/api/usage/summary?window=5h").json()
    for p in j["providers"].values():
        assert p["pct"] is None and p["budget_tokens"] is None


def test_ac3_pct_with_budget(client):
    _seed("o/r", 250, 0)
    _seed("o/r", 40, 0, provider="ica")
    b = {"subscription": {"window": "5h", "tokens": 1000},
         "ica": {"window": "today", "tokens": 400}}
    with _budgets(b):
        j5 = client.get("/api/usage/summary?window=5h").json()
        jt = client.get("/api/usage/summary?window=today").json()
    assert j5["providers"]["subscription"]["pct"] == 25.0
    assert j5["providers"]["subscription"]["budget_tokens"] == 1000
    assert j5["providers"]["ica"]["pct"] is None  # budget is for another window
    assert jt["providers"]["ica"]["pct"] == 10.0


def test_ac3_setting_default_null_and_roundtrip():
    from settings_schema import KNOWN_FIELDS
    assert "usage_budgets" in KNOWN_FIELDS and KNOWN_FIELDS["usage_budgets"]["default"] is None
    from routers import settings_service as ss
    ok = {"subscription": {"window": "5h", "tokens": 1000},
          "ica": {"window": "today", "tokens": 5}}
    ss._validate_settings_body({"usage_budgets": ok})
    ss._validate_settings_body({"usage_budgets": None})
    from fastapi import HTTPException
    for bad in ({"subscription": {"window": "bogus", "tokens": 1}},
                {"subscription": {"window": "5h", "tokens": 0}},
                {"other": {"window": "5h", "tokens": 1}}, "x"):
        with pytest.raises(HTTPException) as e:
            ss._validate_settings_body({"usage_budgets": bad})
        assert e.value.status_code == 422


def test_ac3_put_global_settings_persists_usage_budgets(client):
    store = {}
    ok = {"subscription": {"window": "5h", "tokens": 1000}}
    from routers import settings_service as ss
    with patch.object(ss._settings_repo, "get_setting_scoped", side_effect=lambda *a, **k: dict(store)), \
         patch.object(ss._settings_repo, "set_setting",
                      side_effect=lambda scope, key, val, **k: store.update(val)), \
         patch.object(ss, "_propagate_models_to_sprint_yaml"):
        r = client.put("/api/settings", json={"usage_budgets": ok})
    assert r.status_code == 200, r.text
    assert store["usage_budgets"] == ok


def test_ac4_invalid_window_422(client):
    assert client.get("/api/usage/summary?window=bogus").status_code == 422


def test_ac4_unknown_project_404(client):
    with patch("projects.load_projects", return_value=[{"repo": "a/b"}]):
        r = client.get("/api/usage/summary?window=5h&project=nobody/nothing")
    assert r.status_code == 404


def test_ac4_project_filter(client):
    _seed("a/b", 10, 0)
    _seed("c/d", 99, 0)
    with patch("projects.load_projects", return_value=[{"repo": "a/b"}, {"repo": "c/d"}]), _budgets(None):
        j = client.get("/api/usage/summary?window=5h&project=a/b").json()
    assert j["providers"]["subscription"]["total"] == 10
    assert {p["project"] for p in j["by_project"]} == {"a/b"}
