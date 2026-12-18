"""Tests for #2834: History API order, deleted filter, total/offset (in-process)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).parent.parent
for _p in (str(_REPO), str(_REPO / "apps" / "dashboard")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import db  # noqa: E402
import importlib.util, types  # noqa: E402


def _load_svc():
    rd = _REPO / "apps" / "dashboard" / "routers"
    if "routers" not in sys.modules:
        stub = types.ModuleType("routers")
        stub.__path__ = [str(rd)]
        sys.modules["routers"] = stub
    name = "routers.sprint_history_service"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, rd / "sprint_history_service.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

P = "owner/repo"


@pytest.fixture(autouse=True)
def _db(tmp_path):
    orig = db.DB_PATH
    db.DB_PATH = tmp_path / "t.db"
    db.init_db()
    yield
    db.DB_PATH = orig


def _mk(svc, tmp_path, nums, deleted=()):
    d = tmp_path / "sprints"
    d.mkdir(exist_ok=True)
    for n in nums:
        db.record_sprint_start(f"sprint-{n}", project=P)
    for n in deleted:
        svc.record_deleted_sprint(f"sprint-{n}", P, [])
    return d


def _labels(res):
    return [r["label"] for r in res["sprints"]]


def test_ac1_descending_numeric_no_sprint0_no_deleted(tmp_path):
    svc = _load_svc()
    d = _mk(svc, tmp_path, [2, 9, 10, 100, 1026], deleted=[0])
    labels = _labels(svc.get_sprint_history(sprints_dir=d, project=P, limit=20))
    assert labels == ["sprint-1026", "sprint-100", "sprint-10", "sprint-9", "sprint-2"]
    assert "sprint-0" not in labels


def test_ac2_file_only_newest_sprints_listed_first(tmp_path):
    svc = _load_svc()
    d = _mk(svc, tmp_path, [1026, 1025])
    for n in (1034, 1035):
        (d / f"sprint-{n}-plan.json").write_text(
            json.dumps({"project": P, "status": "completed"}), encoding="utf-8")
    labels = _labels(svc.get_sprint_history(sprints_dir=d, project=P, limit=20))
    assert labels[:2] == ["sprint-1035", "sprint-1034"]


def test_ac3_total_and_offset_paging(tmp_path):
    svc = _load_svc()
    d = _mk(svc, tmp_path, range(1, 46), deleted=[100])
    a = svc.get_sprint_history(sprints_dir=d, project=P, limit=20, offset=0)
    b = svc.get_sprint_history(sprints_dir=d, project=P, limit=20, offset=20)
    assert a["total"] == b["total"] == 45
    assert len(a["sprints"]) == 20 and len(b["sprints"]) == 20
    assert not set(_labels(a)) & set(_labels(b))
    assert _labels(b)[0] == "sprint-25"
    assert b["offset"] == 20 and b["limit"] == 20


def test_ac4_include_deleted(tmp_path):
    svc = _load_svc()
    d = _mk(svc, tmp_path, [5], deleted=[7])
    default = svc.get_sprint_history(sprints_dir=d, project=P)
    full = svc.get_sprint_history(sprints_dir=d, project=P, include_deleted=True)
    assert "sprint-7" not in _labels(default) and default["total"] == 1
    assert "sprint-7" in _labels(full) and full["total"] == 2


def test_ac5_children_after_parent_ascending(tmp_path):
    svc = _load_svc()
    d = _mk(svc, tmp_path, [1023, 1024, 1025])
    for lbl in ("sprint-1024.2", "sprint-1024.1", "sprint-1024.10"):
        db.record_sprint_start(lbl, project=P, parent_label="sprint-1024")
    labels = _labels(svc.get_sprint_history(sprints_dir=d, project=P, limit=50))
    assert labels == ["sprint-1025", "sprint-1024", "sprint-1024.1",
                      "sprint-1024.2", "sprint-1024.10", "sprint-1023"]


def test_endpoint_passes_include_deleted(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    svc = _load_svc()
    import routers.sprint_history as r
    seen = {}
    monkeypatch.setattr(r.sprint_history_service if hasattr(r, "sprint_history_service") else svc,
                        "get_sprint_history",
                        lambda **kw: seen.update(kw) or {"sprints": [], "offset": 0, "limit": 20, "total": 0})
    app = FastAPI(); app.include_router(r.router)
    c = TestClient(app)
    c.get("/api/sprints/history?include_deleted=1")
    assert seen.get("include_deleted") is True
    c.get("/api/sprints/history")
    assert seen.get("include_deleted") is False
