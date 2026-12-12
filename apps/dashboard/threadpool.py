"""Threadpool sizing (#2851).

Chose raising the anyio limiter over converting handlers to ``async def``: the
sync handlers call sqlite/subprocess/file helpers that would block the event
loop if run inline, so async conversion is unsafe without per-handler audit.
A larger limiter keeps cheap endpoints from queueing behind slow ones.
Configurable via COMMANDER_THREADPOOL (default 100).
"""
import os

DEFAULT_THREADPOOL = 100


def threadpool_size(env=None) -> int:
    raw = (os.environ if env is None else env).get("COMMANDER_THREADPOOL", "")
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_THREADPOOL
    return n if n > 0 else DEFAULT_THREADPOOL


def setup_threadpool(env=None) -> int:
    """Set the anyio default thread limiter; must run inside the event loop."""
    import anyio.to_thread  # noqa: PLC0415
    n = threadpool_size(env)
    anyio.to_thread.current_default_thread_limiter().total_tokens = n
    return n
