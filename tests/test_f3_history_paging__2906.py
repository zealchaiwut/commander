"""AC tests for #2906 — History server-side paging, newest first, shared counts."""
from __future__ import annotations

import importlib.util
import os
import sys
import types
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = REPO_ROOT / "apps" / "dashboard"
ROUTERS_DIR = DASHBOARD_DIR / "routers"
for _p in (str(REPO_ROOT), str(DASHBOARD_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")


def _load(name, path):
    if "routers" not in sys.modules:
        stub = types.ModuleType("routers")
        stub.__path__ = [str(ROUTERS_DIR)]
        sys.modules["routers"] = stub
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


import db as db_module  # noqa: E402

svc = _load("routers.sprint_history_service", ROUTERS_DIR / "sprint_history_service.py")
router_mod = _load("routers.sprint_history", ROUTERS_DIR / "sprint_history.py")


@pytest.fixture()
def env(tmp_path, monkeypatch):
    orig = db_module.DB_PATH
    db_module.DB_PATH = tmp_path / "t.db"
    db_module.init_db()
    monkeypatch.setattr(svc, "DEFAULT_SPRINTS_DIR", tmp_path / "none", raising=False)
    app = FastAPI()
    app.include_router(router_mod.router)
    yield TestClient(app), db_module
    db_module.DB_PATH = orig


def _ins(db, label, state, day):
    with db.get_conn() as conn:
        db._create_sprint_lifecycle_tables(conn)
        conn.execute(
            "INSERT INTO sprints (label, project, state, created_at, ended_at) "
            "VALUES (?, '', ?, ?, ?)",
            (label, state, f"2026-01-01T00:00:{day % 60:02d}", f"2026-01-01T00:00:{day % 60:02d}"))
        conn.commit()


def _seed(db, n=50, with_children=True):
    for i in range(1, n + 1):
        _ins(db, f"sprint-{i}", "completed", i)
    if with_children:
        # children of a group that would straddle a page boundary
        for c in (1, 2, 3):
            _ins(db, f"sprint-30.{c}", "completed", 30)


def _page(client, cursor=None, limit=20):
    p = {"limit": limit}
    if cursor:
        p["cursor"] = cursor
    r = client.get("/api/sprints/history", params=p)
    assert r.status_code == 200
    return r.json()


def _all_pages(client):
    pages, cur = [], None
    for _ in range(20):
        b = _page(client, cur)
        pages.append(b)
        cur = b.get("next_cursor")
        if not cur:
            break
    return pages


def test_ac_paging_no_duplicates_or_gaps(env):
    client, db = env
    _seed(db, 50, with_children=False)
    pages = _all_pages(client)
    assert [len(p["sprints"]) for p in pages] == [20, 20, 10]
    labels = [s["label"] for p in pages for s in p["sprints"]]
    assert len(labels) == len(set(labels))
    assert set(labels) == {f"sprint-{i}" for i in range(1, 51)}
    assert pages[-1]["next_cursor"] is None


def test_ac_newest_sprint_first(env):
    client, db = env
    _seed(db, 50, with_children=False)
    _ins(db, "sprint-172", "failed", 5)
    first = _page(client)["sprints"][0]
    assert first["label"] == "sprint-172"


def test_ac_lineage_parent_and_children_same_page(env):
    client, db = env
    _seed(db, 50)
    pages = _all_pages(client)
    where = {}
    for i, p in enumerate(pages):
        for s in p["sprints"]:
            where[s["label"]] = i
    fam = {where[l] for l in ("sprint-30", "sprint-30.1", "sprint-30.2", "sprint-30.3")}
    assert len(fam) == 1
    labels = [s["label"] for p in pages for s in p["sprints"]]
    assert len(labels) == len(set(labels)) == 53


def test_ac_counts_match_sum_of_pages(env):
    client, db = env
    _seed(db, 45)
    _ins(db, "sprint-99", "failed", 9)
    # The HTTP response model omits display_state, so sum the service pages
    # (same code the endpoint calls) to get the per-state breakdown.
    rows, cur = [], None
    for _ in range(20):
        b = svc.get_sprint_history(limit=20, cursor=cur)
        rows += b["sprints"]
        cur = b["next_cursor"]
        if not cur:
            break
    assert len(rows) == sum(len(p["sprints"]) for p in _all_pages(client))
    r = client.get("/api/sprints/history/counts")
    assert r.status_code == 200
    c = r.json()
    assert c["all"] == len(rows)
    by = {}
    for s in rows:
        k = s.get("display_state") or "running"
        by[k] = by.get(k, 0) + 1
    assert c["by_state"] == by
    assert c["failed"] == by.get("failed", 0)
    assert c["done"] == by.get("completed", 0)
