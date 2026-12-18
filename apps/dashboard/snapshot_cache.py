"""Background-refreshed snapshot for the hot polled endpoints (issue #2923).

``/api/status``, ``/api/sidebar``, ``/api/running``, ``/api/sprints/dispatch/{id}``
and ``/api/sprints/{label}/timeline`` used to rebuild their payload per request
(subprocesses, ``gh``, file scans). Handlers now call :func:`serve`, which
returns the in-memory snapshot entry for the request key. A single background
task (:func:`run_loop`) re-runs every registered loader every ``INTERVAL`` s.

* A failed refresh keeps the last good entry and logs; the loop never dies.
* First request for a key (before any refresh) runs the loader once inline as a
  warm-up and stores it, so there is never a 500 for "no snapshot yet".
* Keys not requested for ``IDLE_EVICT`` seconds are dropped so arbitrary
  ``run_id``/``label`` values cannot grow the snapshot forever.
* Until :func:`start` is called (app lifespan) the cache is disabled and
  :func:`serve` calls the loader directly, so code paths that run without the
  lifespan keep their previous per-request behaviour.
"""
from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any, Callable, Hashable

from fastapi import HTTPException

logger = logging.getLogger("snapshot_cache")

INTERVAL = 5.0
IDLE_EVICT = 300.0

_lock = threading.RLock()
_entries: dict[Hashable, dict] = {}
_enabled = False


def _run_loader(loader: Callable[[], Any]) -> tuple:
    """Run a loader, capturing HTTPException so 404s are cacheable."""
    try:
        return ("ok", loader())
    except HTTPException as exc:
        return ("http", exc.status_code, exc.detail)


def _unwrap(outcome: tuple) -> Any:
    if outcome[0] == "ok":
        return outcome[1]
    raise HTTPException(status_code=outcome[1], detail=outcome[2])


def enabled() -> bool:
    return _enabled


def start() -> None:
    global _enabled
    _enabled = True


def stop() -> None:
    global _enabled
    _enabled = False
    clear()


def clear() -> None:
    with _lock:
        _entries.clear()


def serve(key: Hashable, loader: Callable[[], Any]) -> Any:
    """Return the snapshot value for ``key``; warm it inline on first use."""
    if not _enabled:
        return loader()
    with _lock:
        entry = _entries.get(key)
        if entry is not None:
            entry["last_access"] = time.monotonic()
            entry["loader"] = loader
            outcome = entry["outcome"]
        else:
            outcome = None
    if outcome is None:
        outcome = _run_loader(loader)  # warm-up; any other error propagates once
        with _lock:
            _entries[key] = {"outcome": outcome, "loader": loader,
                             "last_access": time.monotonic(),
                             "refreshed_at": time.monotonic()}
    return _unwrap(outcome)


_tick_hooks: list[Callable[[], None]] = []


def add_tick_hook(fn: Callable[[], None]) -> None:
    """Run ``fn`` after every refresh pass on the shared loop (idempotent)."""
    if fn not in _tick_hooks:
        _tick_hooks.append(fn)


def _run_tick_hooks() -> None:
    for fn in list(_tick_hooks):
        try:
            fn()
        except Exception:
            logger.exception("snapshot tick hook failed")


def refresh_all() -> None:
    """Re-run every registered loader; keep the last good value on failure."""
    try:
        _refresh_entries()
    finally:
        _run_tick_hooks()


def _refresh_entries() -> None:
    now = time.monotonic()
    with _lock:
        items = list(_entries.items())
    for key, entry in items:
        if now - entry["last_access"] > IDLE_EVICT:
            with _lock:
                _entries.pop(key, None)
            continue
        try:
            outcome = _run_loader(entry["loader"])
        except Exception:
            logger.exception("snapshot refresh failed for %r; keeping last good", key)
            continue
        with _lock:
            cur = _entries.get(key)
            if cur is not None:
                cur["outcome"] = outcome
                cur["refreshed_at"] = time.monotonic()


async def run_loop(interval: float | None = None) -> None:
    """Background task: refresh forever; cancellation ends it cleanly."""
    while True:
        await asyncio.sleep(INTERVAL if interval is None else interval)
        try:
            await asyncio.to_thread(refresh_all)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("snapshot refresh loop error")
