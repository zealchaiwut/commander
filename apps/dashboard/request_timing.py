"""Per-request timing: ring buffer, slow-request warnings, gh/git subprocess time (#2849).

Lives at the dashboard root (not ``services/``) because a ``services`` package
under apps/dashboard would shadow the repo-level ``services`` package.
"""
from __future__ import annotations

import collections
import contextvars
import logging
import math
import threading
import time
from typing import Optional

_logger = logging.getLogger("commander.request_timing")

BUFFER_SIZE = 2000
SLOW_THRESHOLD_MS = 500.0

_buffer: collections.deque = collections.deque(maxlen=BUFFER_SIZE)
_lock = threading.Lock()
# Mutable accumulator shared with worker threads: {"gh_ms": float}
_current: contextvars.ContextVar = contextvars.ContextVar("request_timing_acc", default=None)


def add_subprocess_ms(ms: float) -> None:
    acc = _current.get()
    if acc is not None:
        acc["gh_ms"] += ms


def timed_run(runner, *args, **kwargs):
    """Call ``runner`` (e.g. subprocess.run) and attribute its duration to the request."""
    t0 = time.perf_counter()
    try:
        return runner(*args, **kwargs)
    finally:
        add_subprocess_ms((time.perf_counter() - t0) * 1000)


def record(method: str, route: str, status: int, duration_ms: float, gh_ms: float) -> None:
    entry = {
        "ts": time.time(),
        "method": method,
        "route": route,
        "status": status,
        "duration_ms": round(duration_ms, 2),
        "gh_ms": round(gh_ms, 2),
    }
    with _lock:
        _buffer.append(entry)
    if duration_ms > SLOW_THRESHOLD_MS:
        _logger.warning(
            "slow request %s %s status=%s duration_ms=%.0f gh_ms=%.0f",
            method, route, status, duration_ms, gh_ms,
        )


class RequestTimingMiddleware:
    """Pure ASGI middleware (no BaseHTTPMiddleware task-group overhead)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        acc = {"gh_ms": 0.0}
        token = _current.set(acc)
        status = {"v": 500}
        t0 = time.perf_counter()

        async def _send(message):
            if message["type"] == "http.response.start":
                status["v"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, _send)
        finally:
            _current.reset(token)
            route = scope.get("route")
            path = getattr(route, "path", None) or scope.get("path", "")
            record(scope.get("method", ""), path, status["v"],
                   (time.perf_counter() - t0) * 1000, acc["gh_ms"])


def _percentile(sorted_vals: list, p: float) -> float:
    if not sorted_vals:
        return 0.0
    k = max(0, math.ceil(p / 100 * len(sorted_vals)) - 1)
    return sorted_vals[k]


def parse_window(window: Optional[str]) -> Optional[float]:
    """'15m' / '30s' / '2h' -> seconds; None/'' -> None (all)."""
    if not window:
        return None
    unit = {"s": 1, "m": 60, "h": 3600}.get(window[-1])
    try:
        return float(window[:-1]) * unit if unit else float(window)
    except ValueError:
        raise ValueError(f"invalid window: {window!r}")


def summary(window_s: Optional[float] = None) -> dict:
    with _lock:
        entries = list(_buffer)
    if window_s is not None:
        cutoff = time.time() - window_s
        entries = [e for e in entries if e["ts"] >= cutoff]
    by_route: dict = collections.defaultdict(list)
    for e in entries:
        by_route[f"{e['method']} {e['route']}"].append(e)
    routes = {}
    for key, es in by_route.items():
        d = sorted(e["duration_ms"] for e in es)
        routes[key] = {
            "count": len(d),
            "p50": _percentile(d, 50),
            "p95": _percentile(d, 95),
            "max": d[-1],
            "slowest": sorted(es, key=lambda e: e["duration_ms"], reverse=True)[:10],
        }
    return {
        "total": len(entries),
        "buffer_size": BUFFER_SIZE,
        "routes": routes,
        "slowest": sorted(entries, key=lambda e: e["duration_ms"], reverse=True)[:10],
    }


def _reset() -> None:
    with _lock:
        _buffer.clear()
