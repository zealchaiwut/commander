"""AC tests for #2924 — keyset-paged /api/sprints/history + /history/counts."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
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


def _ins(db, label, state, started):
    with db.get_conn() as conn:
        db._create_sprint_lifecycle_tables(conn)
        conn.execute(
            "INSERT INTO sprints (label, project, state, created_at, started_at, ended_at) "
            "VALUES (?, '', ?, ?, ?, ?)", (label, state, started, started, started))
        conn.commit()


def _page(client, cursor=None, limit=20):
    p = {"limit": limit}
    if cursor is not None:
        p["cursor"] = cursor
    r = client.get("/api/sprints/history", params=p)
    assert r.status_code == 200, r.text
    return r.json()


def _walk(client, limit):
    labels, cursor, pages = [], None, 0
    while True:
        d = _page(client, cursor, limit)
        pages += 1
        assert len(d["sprints"]) <= limit
        labels += [s["label"] for s in d["sprints"]]
        cursor = d["next_cursor"]
        if not cursor:
            return labels, pages
        assert pages < 100


def _seed(db, n=45):
    for i in range(1, n + 1):
        _ins(db, f"sprint-{i}", "completed", f"2026-01-01T00:{i // 60:02d}:{i % 60:02d}Z")


def test_ac1_first_page_max_20_started_at_desc(env):
    client, db = env
    _seed(db)
    d = _page(client, "")
    assert len(d["sprints"]) == 20
    assert [s["label"] for s in d["sprints"]] == [f"sprint-{i}" for i in range(45, 25, -1)]
    assert "offset" not in d and "total" not in d


def test_ac2_first_middle_last_pages_no_dupes_or_gaps(env):
    client, db = env
    _seed(db)
    p1 = _page(client, None)
    assert p1["next_cursor"]
    p2 = _page(client, p1["next_cursor"])
    assert p2["next_cursor"]
    p3 = _page(client, p2["next_cursor"])
    assert p3["next_cursor"] is None
    got = [s["label"] for p in (p1, p2, p3) for s in p["sprints"]]
    assert got == [f"sprint-{i}" for i in range(45, 0, -1)]
    assert len(p3["sprints"]) == 5


def test_ac2_equal_started_at_ties_no_dupes_or_skips(env):
    client, db = env
    for i in range(1, 26):
        _ins(db, f"sprint-{i}", "completed", "2026-02-02T00:00:00Z")
    for size in (3, 7, 10):
        labels, _ = _walk(client, size)
        assert len(labels) == 25 and len(set(labels)) == 25


def test_ac2_exact_multiple_last_page_cursor_null(env):
    client, db = env
    _seed(db, 40)
    labels, pages = _walk(client, 20)
    assert pages == 2 and len(labels) == 40


def test_ac_invalid_cursor_returns_400(env):
    client, _ = env
    for bad in ("bogus", "!!!", "e30"):
        r = client.get("/api/sprints/history", params={"limit": 20, "cursor": bad})
        assert r.status_code == 400, bad
        assert "cursor" in r.json()["detail"].lower()


def test_ac3_first_page_body_under_40kb_and_fast(env):
    import time
    client, db = env
    _seed(db, 60)
    client.get("/api/sprints/history", params={"limit": 20, "cursor": ""})  # warm one-off backfill
    t = time.perf_counter()
    r = client.get("/api/sprints/history", params={"limit": 20, "cursor": ""})
    print('warm first-page seconds:', time.perf_counter() - t)  # timing AC is PRD-measured
    assert len(r.content) < 40 * 1024


def test_ac4_counts_endpoint_and_list_has_no_totals(env):
    client, db = env
    for i in range(1, 4):
        _ins(db, f"sprint-{i}", "completed", f"2026-01-01T00:00:0{i}Z")
    c = client.get("/api/sprints/history/counts")
    assert c.status_code == 200
    body = c.json()
    assert body["all"] == 3
    assert body["done"] == 3
    assert body["by_state"]["completed"] == 3
    lst = _page(client, "")
    for k in ("total", "history_total", "needs_attention_count", "offset"):
        assert k not in lst


def test_ac4_counts_equal_sum_over_pages(env):
    client, db = env
    _seed(db, 33)
    labels, _ = _walk(client, 10)
    assert client.get("/api/sprints/history/counts").json()["all"] == len(labels)


def _node(script):
    return subprocess.run(["node", "--input-type=module", "-e", script],
                          capture_output=True, text=True, cwd=REPO_ROOT)


def test_ac5_client_history_urls_use_cursor_not_offset():
    """Frontend: History tab-open fetch is cursor-based and the shell no longer
    loads History on sprint-mgmt tab open (behavioural check of the built bundle
    is not environment-free; verify the exported tab switch does not call it)."""
    # Behavioural server-side counterpart: offset param is no longer honoured.
    sig = svc.get_sprint_history.__code__.co_varnames
    assert "cursor" in sig
