"""Issue #2954: backfill runs once per process, one INFO line, 24h log retention."""
import logging
import sqlite3
from unittest.mock import patch

import pytest

import apps.dashboard.db as db
import services.logging as slog


@pytest.fixture
def dbfile(tmp_path, monkeypatch):
    path = tmp_path / "t.db"
    monkeypatch.setattr(db, "DB_PATH", path)
    db._LIFECYCLE_ENSURED.clear()
    yield path
    db._LIFECYCLE_ENSURED.clear()


def _conn(path):
    c = sqlite3.connect(str(path))
    return c


def test_ac1_backfill_runs_once_across_20_calls(dbfile):
    calls = []
    real = db._backfill_immediate_parent_labels
    with patch.object(db, "_backfill_immediate_parent_labels",
                      side_effect=lambda c, *a, **k: (calls.append(1), real(c, *a, **k))[1]):
        for _ in range(20):
            c = _conn(dbfile)
            db._create_sprint_lifecycle_tables(c)
            c.close()
    assert len(calls) == 1


def test_ac3_no_repeated_ddl_after_first_call(dbfile):
    c = _conn(dbfile)
    db._create_sprint_lifecycle_tables(c)
    c.close()
    c = _conn(dbfile)
    stmts = []
    c.set_trace_callback(stmts.append)
    for _ in range(5):
        db._create_sprint_lifecycle_tables(c)
    c.execute("SELECT 1")  # sanity: trace works
    assert [s for s in stmts if "CREATE" in s.upper() or "ALTER" in s.upper()] == []
    c.close()


def _seed_null_rows(path, n):
    c = _conn(path)
    db._create_sprint_lifecycle_tables(c)
    for i in range(n):
        c.execute(
            "INSERT INTO sprints (label, project, state, created_at) VALUES (?, 'o/r', 'draft', 'x')",
            (f"sprint-{i + 1}.{i + 1}",),
        )
    c.commit()
    c.close()
    db._LIFECYCLE_ENSURED.clear()


def test_ac2_single_info_summary_per_run_rows_at_debug(dbfile, caplog, tmp_path):
    _seed_null_rows(dbfile, 30)
    caplog.set_level(logging.DEBUG)
    with patch.object(db, "_find_plan_json", create=True, return_value=None):
        for _ in range(20):
            c = _conn(dbfile)
            db._create_sprint_lifecycle_tables(c)
            c.close()
    bf = [r for r in caplog.records if "backfill_immediate_parent" in r.getMessage()]
    info = [r for r in bf if r.levelno >= logging.INFO]
    assert len(info) == 1
    assert "backfilled 0, skipped 30" in info[0].getMessage()
    assert not [r for r in bf if r.levelno == logging.WARNING]
    assert any(r.levelno == logging.DEBUG for r in bf)


def test_ac4_rotation_capacity_at_least_5x_previous():
    # previous capacity: 10MB * (5 backups + 1 active) = 60MB (~10 min of flood)
    cap = slog._DEFAULT_LOG_MAX_BYTES * (slog._DEFAULT_LOG_BACKUP_COUNT + 1)
    assert cap >= 5 * 60_000_000
    assert slog._DEFAULT_LOG_MAX_BYTES > 10_000_000 or slog._DEFAULT_LOG_BACKUP_COUNT > 5
