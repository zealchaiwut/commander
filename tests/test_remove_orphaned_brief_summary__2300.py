"""#2300: orphaned brief_summary helpers removed; db module still works."""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "dashboard"))


def _db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    import db
    return importlib.reload(db)


def test_ac1_helpers_removed(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch)
    for name in ("get_brief_summary", "set_brief_summary", "delete_brief_summary"):
        assert not hasattr(db, name)


def test_ac2_no_callers_in_runtime_code():
    root = Path(__file__).resolve().parent.parent
    names = ("get_brief_summary(", "set_brief_summary(", "delete_brief_summary(")
    hits = []
    for d in ("apps", "scripts", "services"):
        for p in (root / d).rglob("*.py"):
            if "/tests/" in str(p) or "node_modules" in str(p):
                continue
            t = p.read_text(errors="ignore")
            if any(n in t for n in names):
                hits.append(str(p))
    assert hits == []


def test_ac3_db_still_initialises_and_works(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch)
    with db.get_conn() as conn:
        db._create_brief_summaries_table(conn)
        conn.execute("INSERT INTO brief_summaries VALUES ('home','','2026-01-01','s','m','now')")
        n = conn.execute("SELECT COUNT(*) FROM brief_summaries").fetchone()[0]
    assert n == 1
