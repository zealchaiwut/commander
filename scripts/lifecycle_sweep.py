#!/usr/bin/env python3
"""One-shot sprint lifecycle pass (#2992): complete finished sprints.

A sprint with 0 open tickets is completed when its branch is merged, it has no
unmerged commits, or it ended more than 7 days ago. Local DB only; never
writes to GitHub. Dry-run unless --yes.

  DB_PATH=./apps/dashboard/commander.db ./venv/bin/python3 scripts/lifecycle_sweep.py [--repo owner/repo] [--yes]
"""
import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "apps" / "dashboard"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", help="owner/repo (default: all tracked projects)")
    ap.add_argument("--yes", action="store_true", help="apply (default: dry-run)")
    a = ap.parse_args()
    from routers.sprint_lifecycle_sweep import sweep_all_projects, sweep_project
    if a.repo:
        res = {a.repo: sweep_project(a.repo, dry_run=not a.yes)}
    else:
        res = sweep_all_projects(dry_run=not a.yes)
    for repo, labels in res.items():
        print(f"{repo}: {'completed' if a.yes else 'would complete'} {labels}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
