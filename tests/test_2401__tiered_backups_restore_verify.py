"""Issue #2401: tiered local DB backups and automated restore verification.

All tests use tmp DBs and direct calls / an in-process TestClient; no live HTTP.
"""
from __future__ import annotations

import importlib.util
import os
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))
os.environ.setdefault("DB_PATH", "/tmp/commander-pytest.db")

_spec = importlib.util.spec_from_file_location(
    "dash_backup_2401", REPO_ROOT / "apps" / "dashboard" / "backup.py"
)
backup = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(backup)


def _make_db(path: Path, rows: int = 3, user_version: int = 7) -> None:
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, v TEXT)")
    conn.execute("CREATE TABLE agents (id INTEGER PRIMARY KEY)")
    conn.executemany("INSERT INTO events (v) VALUES (?)", [(f"r{i}",) for i in range(rows)])
    conn.execute("INSERT INTO agents DEFAULT VALUES")
    conn.execute(f"PRAGMA user_version = {user_version}")
    conn.commit()
    conn.close()


def _touch(d: Path, ts: datetime) -> Path:
    p = d / f"commander.db.{ts.strftime('%Y%m%d_%H%M%S')}_000001.bak"
    p.write_bytes(b"x" * 100)
    return p


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in ("HOURLY", "DAILY", "WEEKLY"):
        monkeypatch.delenv(f"COMMANDER_BACKUP_KEEP_{k}", raising=False)
    monkeypatch.delenv("COMMANDER_BACKUP_REPO", raising=False)


class TestTieredRetention:
    def test_defaults(self):
        assert backup._retention_config() == {"hourly": 24, "daily": 7, "weekly": 4}

    def test_env_override(self, monkeypatch):
        monkeypatch.setenv("COMMANDER_BACKUP_KEEP_HOURLY", "2")
        monkeypatch.setenv("COMMANDER_BACKUP_KEEP_DAILY", "junk")
        assert backup._retention_config() == {"hourly": 2, "daily": 7, "weekly": 4}

    def test_tiers_keep_hourly_daily_weekly(self, tmp_path):
        end = datetime(2026, 11, 29, 12, 0, 0)
        t = end
        while t > end - timedelta(days=60):
            _touch(tmp_path, t)
            t -= timedelta(hours=6)
        backup._prune_tiered(tmp_path, {"hourly": 4, "daily": 3, "weekly": 2})
        left = {backup._parse_backup_ts(p) for p in tmp_path.glob("*.bak")}
        for i in range(4):
            assert end - timedelta(hours=6 * i) in left
        assert any(x < end - timedelta(days=1) for x in left)
        assert any(x < end - timedelta(days=3) for x in left)
        assert len(left) <= 4 + 3 + 2
        assert min(left) > end - timedelta(days=21)

    def test_one_per_bucket(self, tmp_path):
        base = datetime(2026, 11, 29, 12, 0, 0)
        for m in (5, 15, 25):
            _touch(tmp_path, base + timedelta(minutes=m))
        backup._prune_tiered(tmp_path, {"hourly": 1, "daily": 0, "weekly": 0})
        left = list(tmp_path.glob("*.bak"))
        assert len(left) == 1 and "122500" in left[0].name

    def test_newest_always_kept_and_zero_byte_removed(self, tmp_path):
        p = _touch(tmp_path, datetime(2026, 11, 29, 12))
        z = tmp_path / "commander.db.20261129_130000_000001.bak"
        z.write_bytes(b"")
        backup._prune_tiered(tmp_path, {"hourly": 0, "daily": 0, "weekly": 0})
        assert p.exists() and not z.exists()

    def test_backup_db_local_default_uses_tiers(self, tmp_path, monkeypatch):
        db = tmp_path / "commander.db"
        _make_db(db)
        bdir = tmp_path / "b"
        bdir.mkdir()
        old = _touch(bdir, datetime(2020, 1, 1, 0))
        for k in ("HOURLY", "DAILY", "WEEKLY"):
            monkeypatch.setenv(f"COMMANDER_BACKUP_KEEP_{k}", "1")
        new = backup.backup_db_local(db, bdir)
        assert new.exists() and not old.exists()

    def test_explicit_n_keep_still_flat(self, tmp_path):
        db = tmp_path / "commander.db"
        _make_db(db)
        bdir = tmp_path / "b"
        for _ in range(4):
            backup.backup_db_local(db, bdir, n_keep=2)
        assert len(list(bdir.glob("*.bak"))) == 2


class TestRestoreVerification:
    def test_backup_restore_roundtrip_passes(self, tmp_path):
        live = tmp_path / "commander.db"
        _make_db(live, rows=5, user_version=7)
        bdir = tmp_path / "b"
        backup.backup_db_local(live, bdir)
        res = backup.verify_latest_backup(bdir, live)
        assert res["ok"], res
        assert res["integrity"] == "ok"
        assert res["user_version"] == 7
        assert res["row_counts"] == {"agents": 1, "events": 5}
        assert (bdir / "restore_verify.json").exists()

    def test_no_backup_fails(self, tmp_path):
        res = backup.verify_latest_backup(tmp_path / "empty")
        assert not res["ok"] and "no local backup" in res["errors"][0]

    def test_corrupt_backup_fails(self, tmp_path):
        bdir = tmp_path / "b"
        bdir.mkdir()
        (bdir / "commander.db.20261129_120000_000001.bak").write_bytes(b"not a database" * 50)
        res = backup.verify_latest_backup(bdir)
        assert not res["ok"] and res["errors"]

    def test_emptied_table_detected_against_live(self, tmp_path):
        live = tmp_path / "commander.db"
        _make_db(live, rows=5)
        bdir = tmp_path / "b"
        backup.backup_db_local(live, bdir)
        newest = backup.list_local_backups(bdir)[0]
        c = sqlite3.connect(str(newest))
        c.execute("DELETE FROM events")
        c.commit()
        c.close()
        res = backup.verify_latest_backup(bdir, live)
        assert not res["ok"]
        assert any("events" in e for e in res["errors"])

    def test_newer_user_version_in_backup_fails(self, tmp_path):
        live = tmp_path / "commander.db"
        _make_db(live, user_version=3)
        bdir = tmp_path / "b"
        backup.backup_db_local(live, bdir)
        newest = backup.list_local_backups(bdir)[0]
        c = sqlite3.connect(str(newest))
        c.execute("PRAGMA user_version = 9")
        c.commit()
        c.close()
        res = backup.verify_latest_backup(bdir, live)
        assert not res["ok"] and any("user_version" in e for e in res["errors"])

    def test_verify_due_daily(self, tmp_path):
        assert backup._verify_due(tmp_path)
        live = tmp_path / "commander.db"
        _make_db(live)
        bdir = tmp_path / "b"
        backup.backup_db_local(live, bdir)
        backup.verify_latest_backup(bdir, live)
        assert not backup._verify_due(bdir)


class TestDashboardStatus:
    def test_warns_without_off_box(self, tmp_path):
        st = backup.get_local_backup_status(tmp_path / "commander.db")
        assert not st["off_box_configured"]
        assert any("off-box" in w for w in st["warnings"])

    def test_no_warning_when_configured(self, tmp_path, monkeypatch):
        monkeypatch.setenv("COMMANDER_BACKUP_REPO", "git@example.com:x/y.git")
        st = backup.get_local_backup_status(tmp_path / "commander.db")
        assert st["off_box_configured"] and st["warnings"] == []

    def test_failure_surfaced(self, tmp_path, monkeypatch):
        monkeypatch.setenv("COMMANDER_BACKUP_REPO", "x")
        bdir = tmp_path / ".commander" / "db-backups"
        backup.verify_latest_backup(bdir)
        st = backup.get_local_backup_status(tmp_path / "commander.db")
        assert st["restore_verify_failed"]
        assert any("FAILED" in w for w in st["warnings"])

    def test_endpoint_in_process(self, tmp_path, monkeypatch):
        monkeypatch.setenv("DB_PATH", str(tmp_path / "commander.db"))
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from routers.backup import router
        app = FastAPI()
        app.include_router(router)
        r = TestClient(app).get("/api/backup/local-status")
        assert r.status_code == 200
        assert any("off-box" in w for w in r.json()["warnings"])
