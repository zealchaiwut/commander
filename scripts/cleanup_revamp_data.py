#!/usr/bin/env python3
"""One-off data cleanup for the revamp (issue #2863).

* Renames the August sprints (sprint-89113, sprint-89113.1, sprint-89114) to a
  sort-last label (``zz-archived-<label>``) in ``sprints`` and ``sprint_history``
  so they no longer sort first in History. History is kept.
* Deletes the DB rows of empty draft sprints, after checking on GitHub that the
  sprint label has 0 open tickets. Refuses otherwise (or if GitHub is unreachable).
* Never deletes GitHub issues or labels. Idempotent.

Default is a dry run; pass --apply to write.

    python scripts/cleanup_revamp_data.py --db dashboard.db            # dry run
    python scripts/cleanup_revamp_data.py --db dashboard.db --apply
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys

ARCHIVE_PREFIX = "zz-archived-"
RENAMES = ["sprint-89113", "sprint-89113.1", "sprint-89114"]
DELETIONS = [
    ("sprint-166", "zealchaiwut/perf-coach"),
    ("sprint-1022.4", "zealchaiwut/commander"),
    ("sprint-1024.2", "zealchaiwut/commander"),
]
RENAME_TABLES = ("sprints", "sprint_history")


def gh_open_count(repo: str, label: str) -> int:
    """Number of open GitHub issues carrying ``label``. Raises on gh failure."""
    out = subprocess.run(
        ["gh", "issue", "list", "--repo", repo, "--label", label,
         "--state", "open", "--json", "number", "--limit", "200"],
        capture_output=True, text=True, check=True,
    ).stdout
    return len(json.loads(out or "[]"))


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def plan(conn, open_count=gh_open_count) -> list[dict]:
    """Compute actions without writing. Each action has kind/label/project/status."""
    actions: list[dict] = []
    for label in RENAMES:
        new = ARCHIVE_PREFIX + label
        for table in RENAME_TABLES:
            if not _has_table(conn, table):
                continue
            n = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE label = ?", (label,)).fetchone()[0]
            if n:
                actions.append({"kind": "rename", "table": table, "label": label,
                                "new_label": new, "rows": n, "status": "pending"})
    for label, repo in DELETIONS:
        if not _has_table(conn, "sprints"):
            break
        n = conn.execute("SELECT COUNT(*) FROM sprints WHERE label = ? AND project = ?",
                         (label, repo)).fetchone()[0]
        if not n:
            continue
        act = {"kind": "delete", "table": "sprints", "label": label, "project": repo,
               "rows": n, "status": "pending"}
        try:
            open_n = open_count(repo, label)
        except Exception as exc:  # unknown => refuse
            act["status"] = f"refused: cannot verify GitHub open tickets ({exc})"
        else:
            if open_n:
                act["status"] = f"refused: {open_n} open ticket(s) on GitHub"
        actions.append(act)
    return actions


def apply(conn, actions: list[dict]) -> None:
    for a in actions:
        if a["status"] != "pending":
            continue
        if a["kind"] == "rename":
            conn.execute(f"UPDATE {a['table']} SET label = ? WHERE label = ?",
                         (a["new_label"], a["label"]))
        else:
            conn.execute("DELETE FROM sprints WHERE label = ? AND project = ?",
                         (a["label"], a["project"]))
        a["status"] = "applied"
    conn.commit()


def describe(a: dict, applied: bool) -> str:
    verb = {"pending": "WOULD" if not applied else "WILL"}.get(a["status"], "")
    if a["kind"] == "rename":
        core = f"rename {a['table']}.label {a['label']} -> {a['new_label']} ({a['rows']} row(s))"
    else:
        core = f"delete {a['table']} row {a['label']} in {a['project']}"
    if a["status"] == "applied":
        return f"APPLIED  {core}"
    if a["status"] == "pending":
        return f"{verb:<8} {core}"
    return f"REFUSED  {core} [{a['status']}]"


def main(argv=None, open_count=gh_open_count) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--db", default=os.environ.get("DB_PATH"), help="SQLite DB path (default: $DB_PATH)")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="print changes only (default)")
    g.add_argument("--apply", action="store_true", help="perform the changes")
    args = p.parse_args(argv)
    if not args.db:
        p.error("--db or DB_PATH required")
    conn = sqlite3.connect(args.db)
    try:
        actions = plan(conn, open_count)
        if args.apply:
            apply(conn, actions)
        print(("APPLY" if args.apply else "DRY RUN (no changes written)") + f" on {args.db}")
        for a in actions:
            print("  " + describe(a, args.apply))
        if not actions:
            print("  nothing to do")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
