"""Mirror freshness for the pure-local polled endpoints (issue #2850).

``/api/version``, ``/api/sidebar``, ``/api/running``, ``/api/run/idle`` and
``/api/status`` read only runtime JSON, SQLite and the GitHub mirror tables.
They never call gh/git. When the mirror's last successful sync is older than
``STALE_AFTER_S`` they add ``stale_since`` (ISO timestamp of that last sync; absent when the mirror never
synced) so clients can show last-known data honestly.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

STALE_AFTER_S = 300  # 5 minutes


def _parse(ts: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def stale_since(repos: Iterable[str]) -> str | None:
    """Oldest last-sync time across *repos* if older than 5 min, else None.

    Local SQLite read only; never raises.
    """
    try:
        import db  # noqa: PLC0415
        now = datetime.now(timezone.utc)
        oldest: str | None = None
        for repo in {r for r in repos if r}:
            ts = db.get_sync_updated_at(f"issues:{repo}")
            dt = _parse(ts) if ts else None
            if dt is None:
                continue  # never synced: nothing is "older than 5 min" to report
            if (now - dt).total_seconds() > STALE_AFTER_S and (oldest is None or ts < oldest):
                oldest = ts
        return oldest
    except Exception:
        return None


def last_synced_at(repo: str) -> str | None:
    """ISO time of the mirror's last successful sync for *repo*, or None. Local read only."""
    try:
        import db  # noqa: PLC0415
        return db.get_sync_updated_at(f"issues:{repo}")
    except Exception:
        return None


def all_project_repos() -> list[str]:
    """Repos the mirror has synced, from local ``sync_state`` only.

    No projects config and no git/gh fallback: those can shell out inside the
    request (e.g. ``git remote get-url origin`` in a bare worktree).
    """
    try:
        import db  # noqa: PLC0415
        with db.get_conn() as conn:
            db._create_sync_state_table(conn)
            rows = conn.execute(
                "SELECT key FROM sync_state WHERE key LIKE 'issues:%'"
            ).fetchall()
        return [r["key"][len("issues:"):] for r in rows if r["key"][len("issues:"):]]
    except Exception:
        return []


def add_stale(body: dict, repos: Iterable[str]) -> dict:
    """Set ``body['stale_since']`` when the mirror for *repos* is stale."""
    s = stale_since(repos)
    if s:
        body["stale_since"] = s
    return body
