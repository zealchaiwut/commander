"""Issue #2400 — BEGIN IMMEDIATE, configurable busy timeout, WAL set once."""
from __future__ import annotations

import os
import sqlite3
import sys
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

import db  # noqa: E402


@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    return tmp_path / "t.db"


def test_default_busy_timeout_raised_and_applied(tmp_db):
    assert db.BUSY_TIMEOUT_MS >= 30_000
    with db.get_conn() as conn:
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == db.BUSY_TIMEOUT_MS


def test_busy_timeout_env_override(monkeypatch):
    monkeypatch.setenv("COMMANDER_DB_BUSY_TIMEOUT_MS", "1234")
    assert db._busy_timeout_ms() == 1234
    monkeypatch.setenv("COMMANDER_DB_BUSY_TIMEOUT_MS", "junk")
    assert db._busy_timeout_ms() == db.DEFAULT_BUSY_TIMEOUT_MS


def test_wal_set_by_init_db_not_get_conn(tmp_path, monkeypatch):
    path = tmp_path / "plain.db"
    _c = sqlite3.connect(path)
    _c.execute("CREATE TABLE x (a)")
    _c.commit()
    _c.close()
    monkeypatch.setattr(db, "DB_PATH", path)
    with db.get_conn() as conn:  # get_conn alone must not switch the mode
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] != "wal"
    db.init_db()
    with db.get_conn() as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_begin_write_takes_write_lock_up_front(tmp_db, monkeypatch):
    """With BEGIN IMMEDIATE a second writer is blocked at BEGIN, not later."""
    monkeypatch.setattr(db, "BUSY_TIMEOUT_MS", 200)
    with db.get_conn() as a, db.get_conn() as b:
        db.begin_write(a)
        a.execute("SELECT 1 FROM agents").fetchall()
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            b.execute("PRAGMA busy_timeout=50")
            db.begin_write(b)
        a.rollback()


def test_concurrent_read_then_write_no_database_locked(tmp_db):
    """Many threads doing read-then-write on the same row: none may raise."""
    with db.get_conn() as c:
        c.execute("CREATE TABLE counter (id INTEGER PRIMARY KEY, n INTEGER)")
        c.execute("INSERT INTO counter VALUES (1, 0)")
        c.commit()
    errors: list[Exception] = []
    per_thread, threads_n = 25, 6

    def worker():
        try:
            for _ in range(per_thread):
                with db.get_conn() as conn:
                    db.begin_write(conn)
                    n = conn.execute("SELECT n FROM counter WHERE id=1").fetchone()[0]
                    conn.execute("UPDATE counter SET n=? WHERE id=1", (n + 1,))
                    conn.commit()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    ts = [threading.Thread(target=worker) for _ in range(threads_n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors, errors
    with db.get_conn() as c:
        assert c.execute("SELECT n FROM counter").fetchone()[0] == per_thread * threads_n


def test_concurrent_real_writers_no_database_locked(tmp_db):
    """Two threads hammer the real read-then-write helpers concurrently."""
    errors: list[Exception] = []

    def starter(tag):
        try:
            for i in range(20):
                db.record_agent_start(i, f"sprint-{tag}", "coder")
                db.record_agent_finish(i, f"sprint-{tag}", "coder", outcome="ok")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    ts = [threading.Thread(target=starter, args=(t,)) for t in (1, 2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors, errors
    with db.get_conn() as c:
        assert c.execute(
            "SELECT COUNT(*) FROM agent_runs WHERE finished_at IS NULL"
        ).fetchone()[0] == 0
