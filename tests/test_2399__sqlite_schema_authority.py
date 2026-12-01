"""Issue #2399 — init_db is the single SQLite schema authority."""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

import db as _db  # noqa: E402


def _shape(path: Path) -> dict:
    conn = sqlite3.connect(path)
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'")]
        return {
            t: {r[1] for r in conn.execute(f'PRAGMA table_info("{t}")')}
            for t in tables
        }
    finally:
        conn.close()


@pytest.fixture
def init_at(tmp_path, monkeypatch):
    def _init(name: str) -> Path:
        p = tmp_path / name
        monkeypatch.setattr(_db, "DB_PATH", p)
        _db.init_db()
        return p
    return _init


def test_fresh_db_records_schema_version(init_at):
    p = init_at("fresh.db")
    conn = sqlite3.connect(p)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == _db.SCHEMA_VERSION
    conn.close()
    assert _db.get_schema_version() == _db.SCHEMA_VERSION


def test_previous_schema_level_upgrades_to_same_shape(init_at, tmp_path, monkeypatch):
    fresh = init_at("fresh.db")
    expected = _shape(fresh)

    # Simulate a DB from the previous release: unstamped, with agent_runs and
    # token_usage lacking later-added columns, plus data that must survive.
    old = tmp_path / "old.db"
    conn = sqlite3.connect(old)
    conn.execute(
        "CREATE TABLE agent_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "issue_number INTEGER NOT NULL, sprint_label TEXT NOT NULL, "
        "agent TEXT NOT NULL, started_at TEXT NOT NULL)"
    )
    conn.execute("INSERT INTO agent_runs (issue_number, sprint_label, agent, started_at) "
                 "VALUES (7, 'sprint-1', 'coder', '2026-01-01T00:00:00Z')")
    conn.execute(
        "CREATE TABLE token_usage (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "session_id TEXT NOT NULL, project TEXT NOT NULL, input_tokens INTEGER NOT NULL, "
        "output_tokens INTEGER NOT NULL, recorded_at TEXT NOT NULL)"
    )
    conn.commit()
    conn.close()
    assert sqlite3.connect(old).execute("PRAGMA user_version").fetchone()[0] == 0

    monkeypatch.setattr(_db, "DB_PATH", old)
    _db.init_db()

    assert _shape(old) == expected
    conn = sqlite3.connect(old)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == _db.SCHEMA_VERSION
    assert conn.execute("SELECT issue_number, agent FROM agent_runs").fetchall() == [(7, "coder")]
    conn.close()


def test_init_db_is_idempotent_and_never_downgrades(init_at):
    p = init_at("a.db")
    conn = sqlite3.connect(p)
    conn.execute(f"PRAGMA user_version = {_db.SCHEMA_VERSION + 5}")
    conn.commit()
    conn.close()
    before = _shape(p)
    _db.init_db()
    assert _shape(p) == before
    assert _db.get_schema_version() == _db.SCHEMA_VERSION + 5


def test_alembic_retired():
    assert not (REPO_ROOT / "alembic").exists()
    assert not (REPO_ROOT / "alembic.ini").exists()
