"""Dispatch events feed + long-poll GET /api/events (issue #2701).

TestClient without lifespan, temp SQLite, injected spawn: no live HTTP.
"""
from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def db(monkeypatch, tmp_path):
    import db as _db
    monkeypatch.setattr(_db, "DB_PATH", tmp_path / "t.db")
    return _db


@pytest.fixture
def client(db):
    import server
    return TestClient(server.app)  # no lifespan


def _emit(db, t, project="o/a", **kw):
    return db.record_dispatch_event(t, project=project, **kw)


def test_table_append_only_columns_and_no_mutation_api(db):
    _emit(db, "run_started", run_id="r", ticket=1, step="coder", payload={"x": 1})
    with db.get_conn() as c:
        cols = {r["name"] for r in c.execute("PRAGMA table_info(dispatch_events)")}
    assert {"id", "type", "project", "run_id", "ticket", "step", "payload", "created_at"} <= cols
    names = [n for n in dir(db) if "dispatch_event" in n]
    assert not [n for n in names if any(w in n for w in ("update", "delete", "remove", "purge"))]
    db.init_db()
    assert db.get_dispatch_events(0)[0]["payload"] == {"x": 1}


def test_ordering_and_cursor_advance(client, db):
    ids = [_emit(db, t) for t in ("run_started", "step_started", "step_finished")]
    j = client.get("/api/events", params={"since": 0}).json()
    assert [e["id"] for e in j["events"]] == ids == sorted(ids)
    assert j["cursor"] == ids[-1]
    j2 = client.get("/api/events", params={"since": ids[0]}).json()
    assert [e["id"] for e in j2["events"]] == ids[1:]
    j3 = client.get("/api/events", params={"since": ids[-1]}).json()
    assert j3 == {"events": [], "cursor": ids[-1]}


def test_empty_table_and_omitted_since(client, db):
    r = client.get("/api/events", params={"since": 0})
    assert r.status_code == 200 and r.json() == {"events": [], "cursor": 0}
    _emit(db, "run_started")
    r = client.get("/api/events", params={"wait": 0})
    assert r.status_code == 200
    assert len(r.json()["events"]) == 1


def test_timeout_returns_empty_with_since_cursor(client, db):
    t0 = time.monotonic()
    r = client.get("/api/events", params={"since": 7, "wait": 0.5})
    assert r.status_code == 200
    assert r.json() == {"events": [], "cursor": 7}
    assert time.monotonic() - t0 >= 0.4


@pytest.mark.parametrize("w", ["61", "-1", "abc"])
def test_wait_validation_422(client, w):
    assert client.get("/api/events", params={"since": 0, "wait": w}).status_code == 422


def test_wait_60_accepted_default_immediate(client, db):
    _emit(db, "run_started")
    assert client.get("/api/events", params={"since": 0, "wait": 60}).status_code == 200
    t0 = time.monotonic()
    client.get("/api/events", params={"since": 99})
    assert time.monotonic() - t0 < 0.5


def test_project_filter(client, db):
    a = _emit(db, "run_started", project="o/a")
    _emit(db, "run_started", project="o/b")
    j = client.get("/api/events", params={"since": 0, "project": "o/a"}).json()
    assert [e["id"] for e in j["events"]] == [a]


def test_wake_on_emit_is_prompt(client, db):
    base = _emit(db, "run_started")
    threading.Timer(0.5, lambda: _emit(db, "step_started")).start()
    t0 = time.monotonic()
    j = client.get("/api/events", params={"since": base, "wait": 10}).json()
    el = time.monotonic() - t0
    assert [e["type"] for e in j["events"]] == ["step_started"]
    assert 0.4 <= el < 1.5


def test_other_project_event_does_not_wake_waiter(client, db):
    threading.Timer(0.2, lambda: _emit(db, "run_started", project="o/b")).start()
    t0 = time.monotonic()
    j = client.get("/api/events", params={"since": 0, "wait": 1, "project": "o/a"}).json()
    assert j["events"] == [] and time.monotonic() - t0 >= 0.9


def test_longpoll_does_not_block_event_loop(db):
    from routers import events_feed

    async def main():
        w = asyncio.create_task(events_feed.get_events(0, 1, None))
        ticks = 0
        t0 = time.monotonic()
        while time.monotonic() - t0 < 0.6:
            await asyncio.sleep(0.02)
            ticks += 1
        await w
        return ticks
    assert asyncio.run(main()) > 15


# ── runner emissions ─────────────────────────────────────────────────────────
def _run(tickets, repo="o/r"):
    from services.sprint_manager.dispatch_runner import DispatchRun
    return DispatchRun(run_id="rr", sprint_label="sprint-1", tickets=list(tickets), repo=repo)


def _spawn(fail=None):
    def s(step, issue, repo, *, cwd, baseline_note, **kw):
        if fail and (step, issue) == fail:
            return False, "boom"
        return True, "ok"
    return s


def _types(db):
    return [e["type"] for e in db.get_dispatch_events(0)]


def test_runner_success_emits_started_steps_queue_finished(db, tmp_path):
    from services.sprint_manager.dispatch_runner import execute_run
    execute_run(_run([5, 6]), repo_root=tmp_path, cwd=tmp_path, spawn=_spawn(), verify=None)
    t = _types(db)
    assert t[0] == "run_started" and t[-1] == "run_finished"
    assert t.count("step_started") == t.count("step_finished") >= 4
    assert t.count("queue_advanced") == 2
    ev = db.get_dispatch_events(0)
    assert all(e["project"] == "o/r" and e["run_id"] == "rr" for e in ev)
    assert [e["id"] for e in ev] == sorted(e["id"] for e in ev)


def test_runner_failure_emits_ticket_failed(db, tmp_path):
    from services.sprint_manager.dispatch_runner import execute_run
    execute_run(_run([5]), repo_root=tmp_path, cwd=tmp_path,
                spawn=_spawn(fail=("coder", 5)), verify=None)
    t = _types(db)
    assert "ticket_failed" in t and t[-1] == "run_finished"
    assert "queue_advanced" not in t
    f = [e for e in db.get_dispatch_events(0) if e["type"] == "ticket_failed"][0]
    assert f["ticket"] == 5


def test_runner_stop_emits_run_stopped(db, tmp_path):
    from services.sprint_manager.dispatch_runner import execute_run, request_stop
    run = _run([1, 2])

    def spawn(step, issue, repo, *, cwd, baseline_note, **kw):
        request_stop(run.run_id, tmp_path)
        return True, "ok"
    out = execute_run(run, repo_root=tmp_path, cwd=tmp_path, spawn=spawn, verify=None)
    assert out.status == "stopped"
    t = _types(db)
    assert t[-1] == "run_stopped" and "run_finished" not in t


def test_event_written_after_state_committed(db, tmp_path, monkeypatch):
    """At emit time the persisted run already reflects the change."""
    from services.sprint_manager import dispatch_runner as dr
    seen = []
    orig = db.record_dispatch_event

    def spy(type, **kw):
        if type == "run_finished":
            seen.append(dr.load_run("rr", tmp_path)["status"])
        return orig(type, **kw)
    monkeypatch.setattr(db, "record_dispatch_event", spy)
    dr.execute_run(_run([5]), repo_root=tmp_path, cwd=tmp_path, spawn=_spawn(), verify=None)
    assert seen and seen[0] != "running"


def test_emit_failure_never_fails_run(db, tmp_path, monkeypatch):
    from services.sprint_manager import dispatch_runner as dr
    monkeypatch.setattr(db, "record_dispatch_event", lambda *a, **k: 1 / 0)
    out = dr.execute_run(_run([5]), repo_root=tmp_path, cwd=tmp_path, spawn=_spawn(), verify=None)
    assert out.status != "failed"
