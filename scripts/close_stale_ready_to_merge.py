#!/usr/bin/env python3
"""Close out stale ``ready_to_merge`` sprint lifecycle rows (issue #2926).

A ``ready_to_merge`` row is stale when its sprint-branch PR is merged/closed or
the branch has no commits ahead of develop. Such rows are set to ``completed``.
Rows whose GitHub lookup fails are left untouched (and reported).

Dry-run by default: prints the rows it would change and writes nothing.
Pass --apply to write. Idempotent: a second --apply reports 0 changes.

Usage:
  python3 scripts/close_stale_ready_to_merge.py [--db PATH] [--apply]
"""
import argparse
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "apps" / "dashboard"))

END_REASON = "stale ready_to_merge closed (#2926)"


def _gh_status(project: str, label: str) -> dict:
    import github_client  # noqa: PLC0415
    return github_client.sprint_branch_status(label, project)


def find_stale(conn: sqlite3.Connection, status_fn=_gh_status) -> tuple[list[dict], list[dict]]:
    """Return (stale rows, rows skipped because the lookup failed)."""
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT label, project FROM sprints WHERE state = 'ready_to_merge' "
        "ORDER BY project, label").fetchall()
    stale, errors = [], []
    for r in rows:
        try:
            st = status_fn(r["project"], r["label"])
        except Exception as exc:  # noqa: BLE001
            errors.append({"label": r["label"], "project": r["project"], "error": str(exc)})
            continue
        if st.get("merged") or not st.get("open_pr") or int(st.get("ahead_by") or 0) <= 0:
            stale.append({"label": r["label"], "project": r["project"]})
    return stale, errors


def run(db_path: str, apply: bool = False, status_fn=_gh_status, out=print) -> int:
    conn = sqlite3.connect(db_path)
    try:
        stale, errors = find_stale(conn, status_fn)
        for r in stale:
            out(f"{'CLOSE' if apply else 'WOULD CLOSE'}: {r['project']} {r['label']} "
                f"ready_to_merge -> completed")
        for e in errors:
            out(f"SKIP (lookup failed): {e['project']} {e['label']}: {e['error']}")
        if apply and stale:
            now = datetime.now(timezone.utc).isoformat()
            conn.executemany(
                "UPDATE sprints SET state='completed', end_reason=?, "
                "ended_at=COALESCE(ended_at, ?) WHERE label=? AND project=? "
                "AND state='ready_to_merge'",
                [(END_REASON, now, r["label"], r["project"]) for r in stale])
            conn.commit()
        out(f"{len(stale)} change(s) {'applied' if apply else 'pending (dry-run; use --apply)'}")
        return len(stale)
    finally:
        conn.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=os.environ.get("DB_PATH", ""),
                    help="SQLite DB path (default: $DB_PATH)")
    ap.add_argument("--apply", action="store_true", help="write changes (default: dry-run)")
    args = ap.parse_args()
    if not args.db:
        ap.error("--db or DB_PATH is required")
    run(args.db, apply=args.apply)
    return 0


if __name__ == "__main__":
    sys.exit(main())
