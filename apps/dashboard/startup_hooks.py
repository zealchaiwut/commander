"""Production-readiness startup hooks, kept out of server.py (400-line cap)."""
from __future__ import annotations

import asyncio
import os
import uuid


async def retention_loop(db, slog) -> None:
    """Daily prune of growth tables. Opt-in: COMMANDER_RETENTION_DAYS=<n> (0/unset = off)."""
    while True:
        try:
            days = int(os.environ.get("COMMANDER_RETENTION_DAYS", "0") or 0)
        except ValueError:
            days = 0
        if days > 0:
            try:
                deleted = await asyncio.to_thread(db.prune_old_rows, days)
                if any(deleted.values()):
                    slog.event("db.retention_pruned", project="dashboard",
                               request_id=str(uuid.uuid4()), **deleted)
            except Exception:
                pass
        await asyncio.sleep(24 * 3600)


def run_startup_checks(slog) -> None:
    """Warn on open writes; mark dispatch runs left running by a dead process."""
    try:
        from routers.auth import warn_if_open  # noqa: PLC0415
        warn_if_open()
    except Exception:
        pass
    try:
        from routers.sprints import _commander_repo_root  # noqa: PLC0415
        from services.sprint_manager.dispatch_runner import mark_stale_runs_interrupted  # noqa: PLC0415
        n = mark_stale_runs_interrupted(_commander_repo_root())
        if n:
            slog.event("dispatch.stale_runs_interrupted", project="dashboard",
                       request_id=str(uuid.uuid4()), count=n)
        from services.sprint_manager.dispatch_runner import resume_interrupted_runs  # noqa: PLC0415
        resumed = resume_interrupted_runs(_commander_repo_root())
        if resumed:
            slog.event("dispatch.resumed_after_restart", project="dashboard",
                       request_id=str(uuid.uuid4()), run_ids=resumed)
    except Exception:
        pass
