"""GET /api/debug/slow — per-route latency summary (issue #2849). Read-only."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

import request_timing

router = APIRouter(tags=["debug"])


@router.get("/api/debug/slow")
def get_slow(window: Optional[str] = Query(None, description="e.g. 15m, 30s, 2h")):
    try:
        secs = request_timing.parse_window(window)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return request_timing.summary(secs)
