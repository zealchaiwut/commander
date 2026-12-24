"""Cross-process concurrency gate for ICA-backed ``claude`` sessions (#2486).

The ICA upstream allows only 2-3 concurrent Claude sessions. Every place
Commander spawns ``claude`` wraps the spawn in :func:`gate`; when the effective
provider is ``ica`` that blocks until one of N slot files can be ``flock``-ed.
With any other provider the gate is a no-op.

Slots are ``fcntl.flock`` locks on ``slot-<i>.lock`` files, so they work across
server threads and ``scripts/*.py`` subprocesses, and the kernel releases a
lock when its holder dies — a crashed agent can never leak a slot.

Environment (mainly for tests / ops):

* ``COMMANDER_LLM_PROVIDER`` — ``ica`` | ``anthropic``; overrides detection.
  Without it the provider is ``ica`` when the agent CLI wrapper
  (``COMMANDER_CLAUDE_BIN``) is named like ``claude-ica``, else ``anthropic``.
* ``COMMANDER_ICA_MAX_CONCURRENCY`` — overrides the ``ica_max_concurrency`` setting.
* ``COMMANDER_LLM_SLOTS_DIR`` — overrides the slot directory.
"""
from __future__ import annotations

import asyncio
import contextlib
import fcntl
import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator, Optional

DEFAULT_CAP = 2
MIN_CAP = 1
MAX_CAP = 5
DEFAULT_TIMEOUT_S = 4 * 3600.0
POLL_INTERVAL_S = 0.2
WAIT_STATUS = "waiting for ICA slot"


class SlotTimeout(TimeoutError):
    """No ICA slot became free within ``timeout_s``."""


# ── provider + cap resolution ────────────────────────────────────────────────

def effective_provider() -> str:
    forced = os.environ.get("COMMANDER_LLM_PROVIDER", "").strip().lower()
    if forced:
        return forced
    from services.sprint_manager.agent_cli import claude_bin
    return "ica" if "ica" in Path(claude_bin()).name.lower() else "anthropic"


def _clamp(value: object) -> int:
    try:
        n = int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return DEFAULT_CAP
    return max(MIN_CAP, min(MAX_CAP, n))


def get_cap() -> int:
    env = os.environ.get("COMMANDER_ICA_MAX_CONCURRENCY", "").strip()
    if env:
        return _clamp(env)
    try:
        from services.sprint_manager import settings_repo
        from services.sprint_manager.settings_schema import APP_CONFIG_KEY
        stored = settings_repo.get_setting_scoped("global", APP_CONFIG_KEY) or {}
        return _clamp(stored.get("ica_max_concurrency", DEFAULT_CAP))
    except Exception:  # noqa: BLE001 — settings store unavailable: use default
        return DEFAULT_CAP


def slots_dir() -> Path:
    override = os.environ.get("COMMANDER_LLM_SLOTS_DIR", "").strip()
    if override:
        d = Path(override)
    else:
        from services.sprint_manager.commander_paths import discover_commander_dir
        d = discover_commander_dir() / "runtime" / "llm-slots"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ── lock primitives ──────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _try_lock(fd: int, op: int = fcntl.LOCK_EX) -> bool:
    try:
        fcntl.flock(fd, op | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _try_take_slot(d: Path, cap: int, meta: dict) -> Optional[int]:
    """Try each slot file in order; return the held fd, or None if all busy."""
    for i in range(cap):
        fd = os.open(str(d / f"slot-{i}.lock"), os.O_RDWR | os.O_CREAT, 0o644)
        if _try_lock(fd):
            os.ftruncate(fd, 0)
            os.pwrite(fd, json.dumps(meta).encode(), 0)
            return fd
        os.close(fd)
    return None


@contextlib.contextmanager
def acquire(
    provider: str,
    role: str,
    issue: Optional[int] = None,
    timeout_s: Optional[float] = DEFAULT_TIMEOUT_S,
    *,
    on_wait: Optional[Callable[[], None]] = None,
    on_acquired: Optional[Callable[[], None]] = None,
    project: Optional[str] = None,
) -> Iterator[None]:
    """Hold one slot for the duration of the block.

    A no-op unless ``provider == "ica"``. Raises :class:`SlotTimeout` after
    ``timeout_s`` of waiting. ``on_wait`` fires once when the call first has to
    wait; ``on_acquired`` fires after a wait ends (only if ``on_wait`` fired).
    """
    if provider != "ica":
        yield
        return

    d = slots_dir()
    cap = get_cap()
    meta = {"role": role, "issue": issue, "since": _now_iso(), "pid": os.getpid(),
            "project": project}

    fd = _try_take_slot(d, cap, meta)
    if fd is None:
        # Advertise ourselves as waiting (a flock held for the wait's duration,
        # so a dead waiter disappears from the count on its own).
        wdir = d / "waiting"
        wdir.mkdir(exist_ok=True)
        wpath = wdir / f"{os.getpid()}-{threading.get_ident()}-{uuid.uuid4().hex[:8]}"
        wfd = os.open(str(wpath), os.O_RDWR | os.O_CREAT, 0o644)
        _try_lock(wfd)
        try:
            if on_wait:
                on_wait()
            deadline = None if timeout_s is None else time.monotonic() + timeout_s
            while fd is None:
                if deadline is not None and time.monotonic() >= deadline:
                    raise SlotTimeout(f"no ICA slot free after {timeout_s}s ({role})")
                time.sleep(POLL_INTERVAL_S)
                cap = get_cap()
                fd = _try_take_slot(d, cap, meta)
        finally:
            os.close(wfd)  # releases the lock
            try:
                wpath.unlink()
            except OSError:
                pass
        if on_acquired:
            on_acquired()
    try:
        yield
    finally:
        os.close(fd)  # closing the fd drops the flock


def gate(
    role: str,
    issue: Optional[int] = None,
    timeout_s: Optional[float] = DEFAULT_TIMEOUT_S,
    *,
    on_wait: Optional[Callable[[], None]] = None,
    on_acquired: Optional[Callable[[], None]] = None,
    project: Optional[str] = None,
):
    """:func:`acquire` using the effective provider. Use this at spawn sites."""
    return acquire(
        effective_provider(), role, issue, timeout_s,
        on_wait=on_wait, on_acquired=on_acquired, project=project,
    )


@contextlib.asynccontextmanager
async def gate_async(role: str, issue: Optional[int] = None,
                     timeout_s: Optional[float] = DEFAULT_TIMEOUT_S):
    """Async spawn sites: acquire in a worker thread so the loop never blocks.

    The slot is held by a dedicated thread that parks until released, because a
    flock belongs to the fd, not the thread — but we keep it simple and acquire
    on a thread, then hold the fd in this coroutine via the same context.
    """
    if effective_provider() != "ica":
        yield
        return
    loop = asyncio.get_running_loop()
    release = threading.Event()
    ready: asyncio.Future = loop.create_future()

    def _holder() -> None:
        try:
            with gate(role, issue, timeout_s):
                loop.call_soon_threadsafe(ready.set_result, None)
                release.wait()
        except BaseException as exc:  # noqa: BLE001
            if not ready.done():
                loop.call_soon_threadsafe(ready.set_exception, exc)

    t = threading.Thread(target=_holder, daemon=True, name="llm-slot-holder")
    t.start()
    try:
        await ready
        yield
    finally:
        release.set()
        await asyncio.to_thread(t.join)


# ── introspection ────────────────────────────────────────────────────────────

def snapshot() -> dict:
    """``{"provider", "cap", "in_use": [{role, issue, since}], "waiting": n}``."""
    provider = effective_provider()
    cap = get_cap()
    out = {"provider": provider, "cap": cap, "in_use": [], "waiting": 0}
    if provider != "ica":
        return out
    d = slots_dir()
    for i in range(MAX_CAP):
        p = d / f"slot-{i}.lock"
        if not p.exists():
            continue
        try:
            fd = os.open(str(p), os.O_RDONLY)
        except OSError:
            continue
        try:
            if _try_lock(fd, fcntl.LOCK_SH):
                continue  # free (lock dropped when fd closes)
            try:
                meta = json.loads(p.read_text(encoding="utf-8") or "{}")
            except (OSError, ValueError):
                meta = {}
            out["in_use"].append({
                "role": meta.get("role"),
                "issue": meta.get("issue"),
                "project": meta.get("project"),
                "since": meta.get("since"),
            })
        finally:
            os.close(fd)
    wdir = d / "waiting"
    if wdir.is_dir():
        for w in wdir.iterdir():
            try:
                fd = os.open(str(w), os.O_RDONLY)
            except OSError:
                continue
            try:
                if _try_lock(fd, fcntl.LOCK_SH):  # nobody holds it: stale
                    try:
                        w.unlink()
                    except OSError:
                        pass
                else:
                    out["waiting"] += 1
            finally:
                os.close(fd)
    return out
