"""Retention prune: old rows deleted, recent kept, off by default."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "dashboard"))

import db  # noqa: E402


def _iso(days_ago):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_prune_old_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    with db.get_conn() as c:
        for days in (1, 200):
            c.execute("INSERT INTO session_events (session_id, event_type, data, created_at) VALUES ('s','e','{}',?)", (_iso(days),))
        c.commit()

    assert db.prune_old_rows(0) == {}  # off by default
    out = db.prune_old_rows(90)
    assert out["session_events"] == 1
    with db.get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM session_events").fetchone()[0] == 1
