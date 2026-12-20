"""Issue #2969: needs-attention ready_to_merge only for open, ahead sprint PRs."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).parent.parent
for p in (_ROOT, _ROOT / "apps" / "dashboard", _ROOT / "scripts"):
    sys.path.insert(0, str(p))

import github_client as gc  # noqa: E402
import close_stale_ready_to_merge as script  # noqa: E402

REPO = "o/lookout"
LABELS = ["sprint-10", "sprint-11", "sprint-12", "sprint-13", "sprint-14", "sprint-15"]
PRS = {
    "sprint-10": ([{"state": "closed", "merged_at": "x"}], 5),   # merged
    "sprint-11": ([{"state": "closed", "merged_at": None}], 5),  # closed
    "sprint-12": ([{"state": "open", "merged_at": None}], 0),    # open, none ahead
    "sprint-13": ([{"state": "closed", "merged_at": "x"}], 0),   # merged
    "sprint-14": ([{"state": "open", "merged_at": None}], 2),    # shown
    "sprint-15": ([], 0),                                        # no PR
}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    if hasattr(gc, "_cache"):
        gc._cache.clear()

    def fake_json(*args, **kw):
        url = args[1]
        label = next(l for l in LABELS if f"sprint/{l}" in url)
        prs, ahead = PRS[label]
        return {"ahead_by": ahead} if "/compare/" in url else prs
    monkeypatch.setattr(gc, "_json", fake_json)

    import db
    from routers import brief_service as bs
    monkeypatch.setattr(db, "get_mirrored_issues", lambda *a, **k: [])
    monkeypatch.setattr(bs, "_sprints_in_state",
                        lambda _db, states, repo, slug:
                        [{"label": l, "state": "ready_to_merge"} for l in LABELS]
                        if "ready_to_merge" in states else [])
    from routers import status_projects as sp
    monkeypatch.setattr(sp, "_failure_reasons", lambda *a, **k: {})
    monkeypatch.setattr(sp, "_stalled_runs", lambda *a, **k: [])
    yield


def _ready():
    from routers import status_projects as sp
    return [r["label"] for r in sp._needs_attention(REPO, Path("/nonexistent"))["ready_to_merge"]]


def test_only_open_ahead_pr_is_shown():
    assert _ready() == ["sprint-14"]


def test_merged_and_closed_never_shown_even_with_ready_row():
    shown = _ready()
    for l in ("sprint-10", "sprint-11", "sprint-13"):
        assert l not in shown


def test_open_pr_with_no_commits_ahead_hidden():
    assert "sprint-12" not in _ready()


def test_lookup_failure_hides_item(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("gh down")
    monkeypatch.setattr(gc, "_json", boom)
    gc._cache.clear()
    assert _ready() == []


def test_datafix_closes_stale_idempotent_and_spares_live(tmp_path):
    db = tmp_path / "t.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE sprints (label TEXT, project TEXT, state TEXT, end_reason TEXT, ended_at TEXT)")
    c.executemany("INSERT INTO sprints (label, project, state) VALUES (?,?,'ready_to_merge')",
                  [(l, REPO) for l in LABELS if l != "sprint-15"])
    c.commit(); c.close()

    def status(project, label):
        prs, ahead = PRS[label]
        return {"open_pr": any(p["state"] == "open" for p in prs),
                "merged": any(p["merged_at"] for p in prs), "ahead_by": ahead}
    logs = []
    assert script.run(str(db), apply=True, status_fn=status, out=logs.append) == 4
    assert sum(1 for l in logs if l.startswith("CLOSE:")) == 4
    rows = dict(sqlite3.connect(db).execute("SELECT label, state FROM sprints").fetchall())
    assert rows["sprint-14"] == "ready_to_merge"
    assert all(rows[l] == "completed" for l in ("sprint-10", "sprint-11", "sprint-12", "sprint-13"))
    assert script.run(str(db), apply=True, status_fn=status, out=lambda m: None) == 0
