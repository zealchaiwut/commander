#!/usr/bin/env python3
"""Rotate launchd-managed dashboard logs (stdlib only).

Any *.log larger than --max-size is gzipped to <name>.<UTC ts>.log.gz in the
same directory, then truncated in place (same inode, so the launchd-held file
descriptor keeps working). *.log.gz archives older than --retention-days
(by mtime) are deleted.
"""
import argparse
import gzip
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_MAX_SIZE = 10 * 1024 * 1024
DEFAULT_RETENTION_DAYS = 14


def rotate(directory: Path, max_size: int, retention_days: float) -> tuple[list[Path], list[Path]]:
    rotated: list[Path] = []
    pruned: list[Path] = []
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    for log in sorted(directory.glob("*.log")):
        if not log.is_file() or log.stat().st_size <= max_size:
            continue
        archive = log.with_name(f"{log.stem}.{stamp}.log.gz")
        with open(log, "rb") as src, gzip.open(archive, "wb") as dst:
            shutil.copyfileobj(src, dst)
        # Truncate in place: keep the inode for the process still writing.
        with open(log, "r+b") as f:
            f.truncate(0)
        rotated.append(archive)

    cutoff = time.time() - retention_days * 86400
    for arc in sorted(directory.glob("*.log.gz")):
        if arc in rotated:
            continue
        if arc.is_file() and arc.stat().st_mtime < cutoff:
            arc.unlink()
            pruned.append(arc)
    return rotated, pruned


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("directory", help="directory containing *.log files")
    p.add_argument("--max-size", type=int, default=DEFAULT_MAX_SIZE,
                   help="size limit in bytes (default: 10 MiB)")
    p.add_argument("--retention-days", type=float, default=DEFAULT_RETENTION_DAYS,
                   help="delete *.log.gz older than this many days (default: 14)")
    args = p.parse_args(argv)

    d = Path(args.directory)
    if not d.is_dir():
        print(f"error: directory not found: {d}", file=sys.stderr)
        return 1
    rotated, pruned = rotate(d, args.max_size, args.retention_days)
    for a in rotated:
        print(f"rotated -> {a}")
    for a in pruned:
        print(f"pruned {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
