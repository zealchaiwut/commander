"""Behavioral tests for #3093: baseline re-record only after a successful uat_signoff merge."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

from routers import sprints as sp  # noqa: E402
import routers.sprint_finish as sf  # noqa: E402
import project_resolver  # noqa: E402
import services.sprint_manager.baseline_recorder as br  # noqa: E402
import services.sprint_manager.commander_paths as cp  # noqa: E402
import services.sprint_manager.complete_after_dispatch as cad  # noqa: E402

PR = {"url": "https://github.com/o/r/pull/9", "number": 9}


@pytest.fixture
def env(monkeypatch, tmp_path):
    calls: list[dict] = []
    monkeypatch.setattr(project_resolver, "resolve_project_path", lambda p: str(tmp_path))
    monkeypatch.setattr(cad, "complete_after_dispatch",
                        lambda **kw: {"ok": True, "sprint_pr": PR, "uat_tickets": []})
    monkeypatch.setattr(cad, "gate_pr",
                        lambda *a, **k: {"ok": True, "already_merged": False, "errors": []})
    monkeypatch.setattr(br, "schedule_post_merge_baseline", lambda **kw: calls.append(kw))
    monkeypatch.setattr(cp, "discover_commander_dir", lambda p: tmp_path)
    app = FastAPI()
    app.include_router(sp.router)
    app.dependency_overrides[sp._require_local_only] = lambda: None
    return TestClient(app), calls, monkeypatch


def _post(client):
    return client.post("/api/sprints/sprint-1/complete-after-dispatch",
                       json={"project": "o/r", "uat_signoff": True})


def _finish(monkeypatch, result=None, exc=None):
    async def fake(*a, **k):
        if exc:
            raise exc
        return result
    monkeypatch.setattr(sf, "finish_sprint_flat", fake)


def test_ac1_ac4_failed_finish_does_not_schedule_baseline(env):
    client, calls, mp = env
    _finish(mp, {"errors": ["PR merge failed: conflict"]})
    r = _post(client).json()
    assert calls == []
    assert r["ok"] is False and r["merged"] is False


def test_ac2_failed_finish_reports_errors(env):
    client, calls, mp = env
    _finish(mp, {"errors": ["PR merge failed: conflict"]})
    r = _post(client).json()
    assert r["errors"] == ["PR merge failed: conflict"]


def test_ac2_finish_http_exception_is_failure(env):
    from fastapi import HTTPException
    client, calls, mp = env
    _finish(mp, exc=HTTPException(409, detail="merge_failed"))
    r = _post(client).json()
    assert calls == [] and r["ok"] is False and r["merged"] is False
    assert any("merge_failed" in e for e in r["errors"])


def test_ac3_merged_with_later_error_is_merged_and_lists_error(env):
    client, calls, mp = env
    _finish(mp, {"errors": ["#5: could not close"]})
    r = _post(client).json()
    assert r["merged"] is True and r["ok"] is True
    assert r["errors"] == ["#5: could not close"]
    assert len(calls) == 1


def test_clean_finish_schedules_baseline(env):
    client, calls, mp = env
    _finish(mp, {"errors": []})
    r = _post(client).json()
    assert r["merged"] is True and r["errors"] == [] and len(calls) == 1
