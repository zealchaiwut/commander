"""Long-poll events feed for dispatch (issue #2701).

Mounted by ``routers/activity.py`` on GET /api/events, which keeps returning
the legacy agent-event list when none of since/wait/project is supplied.

GET /api/events?since=<cursor>&wait=<sec>&project=<name>

``wait`` is validated to 0..60 (422 outside it). While waiting, the DB is
checked every ``_POLL_INTERVAL`` seconds via a worker thread with
``asyncio.sleep`` between checks, so the event loop stays free.
"""
from __future__ import annotations

import asyncio
import time
from typing import Optional

from fastapi import Query

import db

_POLL_INTERVAL = 0.2
MAX_WAIT = 60

# Injectable for tests.
_sleep = asyncio.sleep
_monotonic = time.monotonic


async def get_events(
    since: int = Query(0, ge=0),
    wait: float = Query(0, ge=0, le=MAX_WAIT),
    project: Optional[str] = None,
) -> dict:
    deadline = _monotonic() + wait
    while True:
        events = await asyncio.to_thread(db.get_dispatch_events, since, project)
        if events:
            return {"events": events, "cursor": events[-1]["id"]}
        remaining = deadline - _monotonic()
        if remaining <= 0:
            return {"events": [], "cursor": since}
        await _sleep(min(_POLL_INTERVAL, remaining))
