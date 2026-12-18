"""AC tests for #2863 — scripts/cleanup_revamp_data.py (no live HTTP; gh is injected)."""
import importlib.util
import sqlite3
from pathlib import Path

import pytest

_p = Path(__file__).resolve().parent.parent / "scripts" / "cleanup_revamp_data.py"
_spec = importlib.util.spec_from_file_location("cleanup_revamp_data", _p)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)

PC, CM = "zealchaiwut/perf-coach", "zealchaiwut/commander"


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "t.db"
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE sprints (label TEXT, project TEXT)")
    c.execute("CREATE TABLE sprint_history (label TEXT, project TEXT)")
    for l in mod.RENAMES:
        c.execute("INSERT INTO sprints VALUES (?,?)", (l, CM))
        c.execute("INSERT INTO sprint_history VALUES (?,?)", (l, CM))
    for l, r in mod.DELETIONS:
        c.execute("INSERT INTO sprints VALUES (?,?)", (l, r))
    c.execute("INSERT INTO sprints VALUES ('sprint-1038', ?)", (CM,))
    c.commit()
    c.close()
    return str(path)


def snap(path):
    c = sqlite3.connect(path)
    try:
        return (sorted(c.execute("SELECT * FROM sprints")), sorted(c.execute("SELECT * FROM sprint_history")))
    finally:
        c.close()


def zero(repo, label):
    return 0


def test_dry_run_changes_nothing_and_lists_actions(db, capsys):
    before = snap(db)
    assert mod.main(["--db", db], open_count=zero) == 0
    assert mod.main(["--db", db, "--dry-run"], open_count=zero) == 0
    assert snap(db) == before
    out = capsys.readouterr().out
    for l in mod.RENAMES:
        assert f"{l} -> zz-archived-{l}" in out
    for l, r in mod.DELETIONS:
        assert l in out and r in out
    assert out.count("delete sprints row") == 6  # 3 per run, 2 runs
    assert "APPLIED" not in out


def test_apply_performs_and_refuses_open_tickets(db):
    def open_count(repo, label):
        return 2 if label == "sprint-1024.2" else 0

    mod.main(["--db", db, "--apply"], open_count=open_count)
    sprints, hist = snap(db)
    labels = {(l, p) for l, p in sprints}
    for l in mod.RENAMES:
        assert (l, CM) not in labels
        assert ("zz-archived-" + l, CM) in labels
        assert ("zz-archived-" + l, CM) in set(hist)  # history kept
    assert ("sprint-166", PC) not in labels
    assert ("sprint-1022.4", CM) not in labels
    assert ("sprint-1024.2", CM) in labels  # refused
    assert ("sprint-1038", CM) in labels


def test_apply_refuses_when_github_unreachable(db):
    def boom(repo, label):
        raise RuntimeError("gh down")

    mod.main(["--db", db, "--apply"], open_count=boom)
    labels = {l for l, _ in snap(db)[0]}
    assert {"sprint-166", "sprint-1022.4", "sprint-1024.2"} <= labels


def test_apply_twice_is_idempotent(db):
    mod.main(["--db", db, "--apply"], open_count=zero)
    first = snap(db)
    assert mod.main(["--db", db, "--apply"], open_count=zero) == 0
    assert snap(db) == first
