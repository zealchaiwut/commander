"""Issue #2926: ready-to-merge filter + stale-row cleanup script (behavioral)."""
from __future__ import annotations

import logging
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))
sys.path.insert(0, str(_ROOT / "scripts"))

import github_client as gc  # noqa: E402
import close_stale_ready_to_merge as script  # noqa: E402


@pytest.fixture(autouse=True)
def _clear_cache():
    if hasattr(gc, "_cache"):
        try:
            gc._cache.clear()
        except Exception:
            pass
    yield


def _fake_json(prs, ahead=0, compare_exc=None):
    def fake(*args, **kw):
        url = args[1]
        if "/compare/" in url:
            if compare_exc:
                raise compare_exc
            return {"ahead_by": ahead}
        return prs
    return fake


def _status(monkeypatch, label, prs, ahead=0, **kw):
    monkeypatch.setattr(gc, "_json", _fake_json(prs, ahead, **kw))
    return gc.sprint_ready_to_merge(label, "o/r")


def test_open_and_ahead_shown(monkeypatch):
    assert _status(monkeypatch, "sprint-a1", [{"state": "open", "merged_at": None}], 3) is True


def test_merged_hidden(monkeypatch):
    assert _status(monkeypatch, "sprint-a2", [{"state": "closed", "merged_at": "x"}], 3) is False


def test_closed_unmerged_hidden(monkeypatch):
    assert _status(monkeypatch, "sprint-a3", [{"state": "closed", "merged_at": None}], 3) is False


def test_open_zero_ahead_hidden(monkeypatch):
    assert _status(monkeypatch, "sprint-a4", [{"state": "open", "merged_at": None}], 0) is False


def test_lookup_error_hidden_and_logged(monkeypatch, caplog):
    def boom(*a, **k):
        raise subprocess.CalledProcessError(1, "gh")
    monkeypatch.setattr(gc, "_json", boom)
    with caplog.at_level(logging.ERROR):
        assert gc.sprint_ready_to_merge("sprint-a5", "o/r") is False
    assert any("sprint-a5" in r.getMessage() for r in caplog.records)


def test_overview_hides_non_ready_sprint(monkeypatch):
    from routers import overview
    import db
    monkeypatch.setattr(gc, "cached_open_issues_with_body", lambda repo: [])
    monkeypatch.setattr(gc, "list_all_open_issues", lambda repo_name=None: [])
    monkeypatch.setattr(gc, "list_issues", lambda *a, **k: [])
    monkeypatch.setattr(db, "list_sprints_lifecycle", lambda: [
        {"label": "sprint-10", "project": "o/r", "state": "ready_to_merge"},
        {"label": "sprint-11", "project": "o/r", "state": "ready_to_merge"}])
    monkeypatch.setattr(gc, "sprint_ready_to_merge", lambda s, repo=None: s == "sprint-11")
    kinds = {(r["kind"], r["sprint"]) for r in overview._project_rows({"repo": "o/r"})}
    assert ("ready_to_merge", "sprint-11") in kinds
    assert ("ready_to_merge", "sprint-10") not in kinds


# ---- script ----------------------------------------------------------------

def _mkdb(path):
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE sprints (label TEXT NOT NULL, project TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT 'draft', created_at TEXT, started_at TEXT, ended_at TEXT,
        end_reason TEXT, parent_label TEXT, PRIMARY KEY(label, project))""")
    conn.executemany("INSERT INTO sprints(label,project,state) VALUES(?,?,?)", [
        ("sprint-10", "o/r", "ready_to_merge"),   # merged
        ("sprint-11", "o/r", "ready_to_merge"),   # 0 ahead
        ("sprint-12", "o/r", "ready_to_merge"),   # open + ahead
        ("sprint-13", "o/r", "ready_to_merge"),   # lookup error
        ("sprint-14", "o/r", "running"),          # other state
    ])
    conn.commit()
    conn.close()


def _fn(project, label):
    if label == "sprint-13":
        raise RuntimeError("gh down")
    return {"sprint-10": {"open_pr": False, "merged": True, "ahead_by": 0},
            "sprint-11": {"open_pr": True, "merged": False, "ahead_by": 0},
            "sprint-12": {"open_pr": True, "merged": False, "ahead_by": 2},
            "sprint-14": {"open_pr": False, "merged": True, "ahead_by": 0}}[label]


def _dump(path):
    c = sqlite3.connect(path)
    try:
        return c.execute("SELECT * FROM sprints ORDER BY label").fetchall()
    finally:
        c.close()


def test_script_dry_run_apply_idempotent(tmp_path):
    db = str(tmp_path / "t.db")
    _mkdb(db)
    before = _dump(db)
    out = []
    assert script.run(db, apply=False, status_fn=_fn, out=out.append) == 2
    assert _dump(db) == before
    assert any("sprint-10" in l for l in out) and any("sprint-11" in l for l in out)

    assert script.run(db, apply=True, status_fn=_fn, out=lambda *_: None) == 2
    states = {r[0]: r[2] for r in _dump(db)}
    assert states == {"sprint-10": "completed", "sprint-11": "completed",
                      "sprint-12": "ready_to_merge", "sprint-13": "ready_to_merge",
                      "sprint-14": "running"}
    after = _dump(db)
    out2 = []
    assert script.run(db, apply=True, status_fn=_fn, out=out2.append) == 0
    assert _dump(db) == after
    assert any(l.startswith("0 change") for l in out2)
