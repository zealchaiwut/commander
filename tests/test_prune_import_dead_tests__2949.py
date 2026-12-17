"""AC tests for #2949: db.py coerces str DB_PATH; temp-DB init works; dead tests gone."""
import importlib
import os
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))
import db  # noqa: E402


def test_ac2_str_db_path_is_coerced(tmp_path, monkeypatch):
    p = tmp_path / "x.db"
    monkeypatch.setattr(db, "DB_PATH", str(p))
    assert db._db_path() == p
    # startup integrity check must not raise AttributeError on str
    db._startup_integrity_check()  # missing file -> no-op


def test_ac2_str_db_path_with_existing_db(tmp_path, monkeypatch):
    p = tmp_path / "y.db"
    sqlite3.connect(p).execute("create table t(a)").connection.commit()
    monkeypatch.setattr(db, "DB_PATH", str(p))
    db._startup_integrity_check()
    assert db.alert_if_corrupt() == "ok"


def test_ac2_path_db_path_still_works(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "z.db")
    assert isinstance(db._db_path(), Path)


def test_ac2_init_db_creates_fresh_file(tmp_path, monkeypatch):
    p = tmp_path / "fresh.db"
    monkeypatch.setattr(db, "DB_PATH", str(p))
    db.init_db()
    assert p.exists() and p.stat().st_size > 0


@pytest.mark.parametrize("name", [
    "test_1269__extract_config_to_config_py.py",
    "test_1277__extract_timekeeping_helpers.py",
    "test_1415__slot_capacity_in_sprint_snapshot.py",
    "test_1427__serial_dispatch_routing_reason.py",
    "test_2081__overnight_pool_branch.py",
    "test_575__estimate_vs_actual.py",
])
def test_ac1_dead_tests_removed_and_their_modules_really_gone(name):
    assert not (ROOT / "tests" / name).exists()


def test_ac1_dead_subject_modules_not_importable():
    for mod in ("sprint_manager.config", "sprint_manager.state", "sprint_manager.worktree_pool"):
        with pytest.raises(ImportError):
            importlib.import_module(mod)


def test_ac4_frontend_tests_untouched():
    import subprocess
    out = subprocess.run(["git", "diff", "--name-only", "origin/sprint/sprint-1048...HEAD", "--", "tests/frontend"],
                         cwd=ROOT, capture_output=True, text=True).stdout
    assert out.strip() == ""
