"""Hourly rolling local backup for commander.db (issue #1901).

Writes a timestamped .bak copy using SQLite's online-backup API (safe under
concurrent writes), keeps the N newest VERIFIED copies, and starts a periodic
timer at server startup. Intentionally separate from the gist/repo
authority-DB backup in services/sprint_manager/backup.py.

Hardening (issue #2036)
-----------------------
* Source DB is checked with PRAGMA integrity_check BEFORE writing.  A corrupt
  source is refused; the existing rotation is left intact.
* The backup copy is checked with PRAGMA integrity_check AFTER writing.  A
  copy that fails is deleted immediately — it is never rotated in.
* The result is also checked for 0 bytes and for a drastic size drop relative
  to the previous good backup (threshold: 10 % of previous size).
* _prune_backups counts only non-zero files toward n_keep, so an invalid
  legacy file never crowds out a good one.
* start_local_backup_scheduler() registers the backup dir with db.py so the
  startup fatal message names a VERIFIED backup, not merely the newest file.

Public API
----------
backup_db_local(db_path, backup_dir, n_keep=None) -> Path
list_local_backups(backup_dir)                   -> list[Path]
verify_latest_backup(backup_dir, live_db=None)   -> dict   (issue #2401)
get_local_backup_status(db_path=None)            -> dict   (issue #2401)
start_local_backup_scheduler()                   -> None

Tiered retention and restore verification (issue #2401)
-------------------------------------------------------
* ``n_keep=None`` (the default) prunes with tiered retention: the newest
  backup per hour for N hours, per day for N days, per ISO week for N weeks
  (env COMMANDER_BACKUP_KEEP_HOURLY / _DAILY / _WEEKLY, defaults 24/7/4).
  An explicit ``n_keep`` keeps the legacy flat "newest N" behaviour.
* verify_latest_backup restores the newest backup into a temp dir and runs
  PRAGMA integrity_check, reads user_version and row counts.  The result is
  persisted to ``restore_verify.json`` in the backup dir; the scheduler runs it
  at most once a day and failures surface via GET /api/backup/local-status.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

_logger = logging.getLogger("backup.local")

_local_scheduler_started: bool = False
_local_scheduler_timer: Optional[threading.Timer] = None
_BACKUP_INTERVAL_SECS: int = 3600  # 1 hour

# Minimum fraction of the previous good backup's size the new backup must be.
# A result smaller than this is considered "drastically shrunk" and is
# discarded.  0.10 = reject if new backup < 10 % of previous good backup size.
_MIN_SIZE_RATIO: float = 0.10


# ── Internal helpers ─────────────────────────────────────────────────────────

def _check_integrity(db_path: Path) -> str:
    """Run PRAGMA integrity_check on db_path.  Returns 'ok' or an error string.

    Duplicates db.check_db_integrity to avoid a circular import at module
    level (backup.py is loaded by startup.py which has already imported db).
    """
    if not db_path.exists():
        return f"error: file not found: {db_path}"
    if db_path.stat().st_size == 0:
        return "error: database file is empty"
    try:
        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            return row[0] if row else "error: no result from integrity_check"
        except sqlite3.DatabaseError as exc:
            return f"error: {exc}"
        finally:
            conn.close()
    except Exception as exc:
        return f"error: could not open db: {exc}"


def _prev_valid_backup_size(backup_dir: Path) -> Optional[int]:
    """Return the byte size of the most recent non-zero .bak file, or None."""
    if not backup_dir.exists():
        return None
    baks = sorted(backup_dir.glob("*.bak"), key=lambda p: p.name, reverse=True)
    for bak in baks:
        try:
            sz = bak.stat().st_size
            if sz > 0:
                return sz
        except OSError:
            pass
    return None


# ── Public API ───────────────────────────────────────────────────────────────

def backup_db_local(
    db_path: Path,
    backup_dir: Path,
    n_keep: Optional[int] = None,
) -> Path:
    """Write a verified timestamped .bak copy of db_path to backup_dir.

    Hardening guards (issue #2036):
    1. Pre-write: source DB must pass PRAGMA integrity_check.
    2. Post-write: result must be non-zero bytes AND not drastically smaller
       than the previous good backup.
    3. Post-write: copy must pass PRAGMA integrity_check.
    4. Prune only after a verified backup is written so the rotation never
       loses a known-good backup in favour of an invalid one.

    Raises RuntimeError (with a CRITICAL log) if the backup cannot safely be
    written.  The existing rotation is left intact in every failure path.
    Returns the path of the new backup file on success.
    """
    # ── AC1a: source integrity pre-flight ────────────────────────────────────
    src_status = _check_integrity(db_path)
    if src_status != "ok":
        _logger.critical(
            "BACKUP SKIPPED — source DB failed PRAGMA integrity_check: %s "
            "— existing rotation is untouched",
            src_status,
        )
        raise RuntimeError(
            f"backup refused: source DB is corrupt ({src_status})"
        )

    # ── Size reference for ratio guard ───────────────────────────────────────
    prev_size = _prev_valid_backup_size(backup_dir)

    # ── Write backup via SQLite online-backup API ────────────────────────────
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    dest = backup_dir / f"{db_path.name}.{ts}.bak"

    src_conn: Optional[sqlite3.Connection] = None
    dst_conn: Optional[sqlite3.Connection] = None
    backup_ok = False
    try:
        src_conn = sqlite3.connect(str(db_path))
        dst_conn = sqlite3.connect(str(dest))
        src_conn.backup(dst_conn)
        backup_ok = True
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()
        # Clean up a partial/empty destination so rotation stays uncontaminated
        if not backup_ok and dest.exists():
            try:
                dest.unlink()
            except OSError:
                pass

    if not backup_ok:
        # Should be unreachable (exception already propagating), but guard it.
        raise RuntimeError("backup_db_local: src.backup() failed unexpectedly")

    # ── AC1b: zero-byte result guard ─────────────────────────────────────────
    dest_size = dest.stat().st_size
    if dest_size == 0:
        try:
            dest.unlink()
        except OSError:
            pass
        _logger.critical(
            "BACKUP DISCARDED — result was 0 bytes (source may be corrupt or "
            "unreadable under concurrent I/O) — existing rotation is untouched"
        )
        raise RuntimeError("backup refused: backup result was 0 bytes")

    # ── AC1c: drastic-shrink guard ───────────────────────────────────────────
    if prev_size is not None and _MIN_SIZE_RATIO > 0:
        min_expected = int(prev_size * _MIN_SIZE_RATIO)
        if dest_size < min_expected:
            try:
                dest.unlink()
            except OSError:
                pass
            _logger.critical(
                "BACKUP DISCARDED — result (%d B) is < %.0f %% of the "
                "previous good backup (%d B) — rotation untouched",
                dest_size,
                _MIN_SIZE_RATIO * 100,
                prev_size,
            )
            raise RuntimeError(
                f"backup refused: result ({dest_size} B) is drastically "
                f"smaller than the previous good backup ({prev_size} B)"
            )

    # ── AC2: post-write verification ─────────────────────────────────────────
    copy_status = _check_integrity(dest)
    if copy_status != "ok":
        try:
            dest.unlink()
        except OSError:
            pass
        _logger.critical(
            "BACKUP DISCARDED — copy failed PRAGMA integrity_check: %s "
            "— existing rotation is untouched",
            copy_status,
        )
        raise RuntimeError(
            "backup refused: backup copy failed integrity_check "
            f"({copy_status})"
        )

    # ── AC4: prune only after a verified backup is written ───────────────────
    if n_keep is None:
        _prune_tiered(backup_dir)
    else:
        _prune_backups(backup_dir, n_keep)
    _logger.info(
        "local backup written and verified: %s (%d B)", dest, dest_size
    )
    return dest


def _prune_backups(backup_dir: Path, n_keep: int) -> None:
    """Keep the n_keep newest non-zero .bak files; delete others.

    Counts only non-zero-byte files toward n_keep (AC4: an invalid/empty
    legacy file is never allowed to crowd out a known-good backup).
    Zero-byte files are deleted regardless of position.
    """
    baks = sorted(backup_dir.glob("*.bak"), key=lambda p: p.name, reverse=True)
    valid_kept = 0
    for bak in baks:
        try:
            sz = bak.stat().st_size
        except OSError:
            continue
        if sz > 0 and valid_kept < n_keep:
            valid_kept += 1
            # keep this backup
        else:
            try:
                bak.unlink()
            except OSError:
                pass


# ── Tiered retention (issue #2401) ───────────────────────────────────────────

_DEFAULT_KEEP = {"hourly": 24, "daily": 7, "weekly": 4}
_TS_RE = re.compile(r"\.(\d{8})_(\d{6})(?:_\d+)?\.bak$")


def _retention_config() -> dict[str, int]:
    """Tier sizes from env, falling back to 24 hourly / 7 daily / 4 weekly."""
    cfg = {}
    for tier, default in _DEFAULT_KEEP.items():
        raw = os.environ.get(f"COMMANDER_BACKUP_KEEP_{tier.upper()}", "").strip()
        try:
            val = int(raw) if raw else default
        except ValueError:
            val = default
        cfg[tier] = max(val, 0)
    return cfg


def _parse_backup_ts(path: Path) -> Optional[datetime]:
    m = _TS_RE.search(path.name)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
    except ValueError:
        return None


def _prune_tiered(backup_dir: Path, keep: Optional[dict[str, int]] = None) -> None:
    """Keep the newest backup of each of the last N hours, days and ISO weeks.

    Zero-byte files are always deleted.  Files whose names carry no timestamp
    are left alone (never guess about foreign files).  The newest valid backup
    is always retained.
    """
    keep = keep or _retention_config()
    baks = sorted(backup_dir.glob("*.bak"), key=lambda p: p.name, reverse=True)
    keepers: set[Path] = set()
    buckets: dict[str, list[str]] = {"hourly": [], "daily": [], "weekly": []}
    key_fns = {
        "hourly": lambda t: t.strftime("%Y%m%d%H"),
        "daily": lambda t: t.strftime("%Y%m%d"),
        "weekly": lambda t: "%d-W%02d" % tuple(t.isocalendar()[:2]),
    }
    newest_valid: Optional[Path] = None
    for bak in baks:  # newest first -> first seen per bucket is the newest
        try:
            sz = bak.stat().st_size
        except OSError:
            continue
        if sz == 0:
            try:
                bak.unlink()
            except OSError:
                pass
            continue
        if newest_valid is None:
            newest_valid = bak
        ts = _parse_backup_ts(bak)
        if ts is None:
            keepers.add(bak)
            continue
        for tier, fn in key_fns.items():
            k = fn(ts)
            seen = buckets[tier]
            if k in seen:
                continue
            if len(seen) < keep[tier]:
                seen.append(k)
                keepers.add(bak)
    if newest_valid is not None:
        keepers.add(newest_valid)
    for bak in baks:
        if bak not in keepers and bak.exists():
            try:
                bak.unlink()
            except OSError:
                pass


# ── Restore verification (issue #2401) ───────────────────────────────────────

_VERIFY_FILE = "restore_verify.json"
_VERIFY_INTERVAL = timedelta(hours=24)


def _user_tables(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [r[0] for r in rows]


def _db_profile(path: Path) -> dict:
    """integrity / user_version / per-table row counts for a SQLite file."""
    conn = sqlite3.connect(str(path))
    try:
        row = conn.execute("PRAGMA integrity_check").fetchone()
        integrity = row[0] if row else "error: no result"
        user_version = conn.execute("PRAGMA user_version").fetchone()[0]
        counts = {
            t: conn.execute('SELECT COUNT(*) FROM "%s"' % t.replace('"', '""')).fetchone()[0]
            for t in _user_tables(conn)
        }
        return {"integrity": integrity, "user_version": user_version, "row_counts": counts}
    finally:
        conn.close()


def verify_latest_backup(backup_dir: Path, live_db: Optional[Path] = None) -> dict:
    """Restore the newest backup into a temp dir and sanity-check it.

    Checks: PRAGMA integrity_check == ok; at least one table; if ``live_db``
    is given, every table with rows in the live DB is non-empty in the backup,
    and the backup's user_version is not newer than the live DB's.  The live
    DB is only read.  The result dict is persisted to
    ``<backup_dir>/restore_verify.json`` and returned:
    {ok, checked_at, backup, errors, integrity, user_version, row_counts}.
    """
    result: dict = {
        "ok": False,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "backup": None,
        "errors": [],
    }
    errors: list[str] = result["errors"]
    try:
        baks = [b for b in list_local_backups(backup_dir) if b.stat().st_size > 0]
        if not baks:
            errors.append("no local backup found to verify")
        else:
            newest = baks[0]
            result["backup"] = newest.name
            with tempfile.TemporaryDirectory(prefix="commander-restore-verify-") as td:
                restored = Path(td) / "restored.db"
                src = sqlite3.connect(str(newest))
                dst = sqlite3.connect(str(restored))
                try:
                    src.backup(dst)
                finally:
                    dst.close()
                    src.close()
                prof = _db_profile(restored)
                result.update(prof)
                if prof["integrity"] != "ok":
                    errors.append(f"integrity_check failed: {prof['integrity']}")
                if not prof["row_counts"]:
                    errors.append("restored DB has no tables")
                if live_db is not None and Path(live_db).exists():
                    live = _db_profile(Path(live_db))
                    if prof["user_version"] > live["user_version"]:
                        errors.append(
                            f"backup user_version {prof['user_version']} is newer "
                            f"than live {live['user_version']}"
                        )
                    for tbl, n in live["row_counts"].items():
                        if n > 0 and prof["row_counts"].get(tbl, 0) == 0:
                            errors.append(
                                f"table {tbl!r} empty or missing in backup "
                                f"(live has {n} rows)"
                            )
    except Exception as exc:  # noqa: BLE001 - report, never raise from a cron job
        errors.append(f"restore verification crashed: {exc}")
    result["ok"] = not errors
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        (backup_dir / _VERIFY_FILE).write_text(json.dumps(result, indent=2), encoding="utf-8")
    except OSError:
        _logger.warning("could not persist restore verification result", exc_info=True)
    if result["ok"]:
        _logger.info("restore verification passed: %s", result["backup"])
    else:
        _logger.critical("RESTORE VERIFICATION FAILED: %s", "; ".join(errors))
    return result


def _read_verify_result(backup_dir: Path) -> Optional[dict]:
    try:
        return json.loads((backup_dir / _VERIFY_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _verify_due(backup_dir: Path) -> bool:
    last = _read_verify_result(backup_dir)
    if not last:
        return True
    try:
        at = datetime.fromisoformat(last["checked_at"])
    except (KeyError, ValueError):
        return True
    return datetime.now(timezone.utc) - at >= _VERIFY_INTERVAL


def off_box_backup_configured() -> bool:
    """True when COMMANDER_BACKUP_REPO (the off-box DB dump target) is set."""
    return bool(os.environ.get("COMMANDER_BACKUP_REPO", "").strip())


def get_local_backup_status(db_path: Optional[Path] = None) -> dict:
    """Dashboard payload: restore-verify result and off-box warning.

    Reads persisted state only (cheap; safe to call per request).
    """
    if db_path is None:
        raw = os.environ.get("DB_PATH", "").strip()
        db_path = Path(raw) if raw else None
    backup_dir = (db_path.parent / ".commander" / "db-backups") if db_path else None
    verify = _read_verify_result(backup_dir) if backup_dir else None
    warnings: list[str] = []
    if not off_box_backup_configured():
        warnings.append(
            "No off-box DB backup configured (set COMMANDER_BACKUP_REPO); "
            "local backups do not survive loss of this disk."
        )
    if verify is not None and not verify.get("ok"):
        warnings.append(
            "Latest restore verification FAILED: " + "; ".join(verify.get("errors", []))
        )
    return {
        "backup_count": len(list_local_backups(backup_dir)) if backup_dir else 0,
        "retention": _retention_config(),
        "restore_verify": verify,
        "restore_verify_failed": bool(verify is not None and not verify.get("ok")),
        "off_box_configured": off_box_backup_configured(),
        "warnings": warnings,
    }


def list_local_backups(backup_dir: Path) -> list[Path]:
    """Return .bak files in backup_dir newest-first; [] if dir missing."""
    if not backup_dir.exists():
        return []
    return sorted(backup_dir.glob("*.bak"), key=lambda p: p.name, reverse=True)


def _run_local_backup_in_thread() -> None:
    """Execute one backup cycle and reschedule for the next interval."""
    db_path_str = os.environ.get("DB_PATH", "").strip()
    if db_path_str:
        db_path = Path(db_path_str)
        if db_path.exists():
            backup_dir = db_path.parent / ".commander" / "db-backups"
            try:
                dest = backup_db_local(db_path, backup_dir)
                _logger.info("local backup written: %s", dest)
                # Drive WAL checkpointing so the WAL file does not grow
                # unboundedly; pairs with the backup tick (issue #2013).
                try:
                    import db as _db_mod  # noqa: PLC0415 — lazy import
                    busy, log, ckpt = _db_mod.run_wal_checkpoint(db_path)
                    _logger.debug(
                        "WAL checkpoint after backup: "
                        "busy=%d log=%d checkpointed=%d",
                        busy, log, ckpt,
                    )
                except Exception:
                    _logger.warning(
                        "WAL checkpoint failed (non-fatal)", exc_info=True
                    )
                if _verify_due(backup_dir):
                    verify_latest_backup(backup_dir, db_path)
            except RuntimeError as exc:
                # backup_db_local raises RuntimeError for validated refusals
                # (corrupt source, 0-byte result, failed copy verify).
                # Root cause logged at CRITICAL inside backup_db_local.
                _logger.warning(
                    "local backup refused — existing rotation intact: %s", exc
                )
            except Exception:
                _logger.exception("local backup failed unexpectedly")
    _schedule_next()


def _schedule_next() -> None:
    global _local_scheduler_timer
    t = threading.Timer(_BACKUP_INTERVAL_SECS, _run_local_backup_in_thread)
    t.daemon = True
    t.start()
    _local_scheduler_timer = t


def start_local_backup_scheduler() -> None:
    """Register hourly local backup timer.  Call once at startup.  Idempotent.

    Also registers the backup directory with db.py so that
    _startup_integrity_check can name a VERIFIED backup in its restore hint
    rather than merely the newest file by mtime (issue #2036).  Mirrors what
    the dead duplicate in services/sprint_manager/backup.py does via
    db.set_local_backup_dir(), but for the LIVE scheduler path.
    """
    global _local_scheduler_started
    if _local_scheduler_started:
        return
    _local_scheduler_started = True

    # Wire the backup dir into db.py so the startup integrity error message
    # points at the correct directory (and _find_best_backup can scan it).
    db_path_str = os.environ.get("DB_PATH", "").strip()
    if db_path_str:
        _backup_dir = Path(db_path_str).parent / ".commander" / "db-backups"
        try:
            import db as _db_mod  # noqa: PLC0415 — lazy import
            _db_mod.set_local_backup_dir(_backup_dir)
        except Exception:
            _logger.warning(
                "could not register backup dir with db.py; restore hint may "
                "fall back to hardcoded path",
                exc_info=True,
            )

    _schedule_next()
