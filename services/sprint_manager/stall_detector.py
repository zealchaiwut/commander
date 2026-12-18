"""Stall / crash detection for dispatched agent steps (issue #2702).

A step that stops producing output and heartbeats would otherwise hold a run
open indefinitely. The dispatch runner watches each spawned step and ends the
run with ``stop_reason=stalled`` (silent for ``stall_minutes``) or ``crashed``
(the step's process no longer exists).

Activity signal: the mtime of a per-run heartbeat file. The agent's hooks and
the runner's output readers touch it (``COMMANDER_HEARTBEAT_FILE``). All timing
takes an injectable ``now`` so tests never sleep.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Optional

DEFAULT_STALL_MINUTES = 30
STALLED = "stalled"
CRASHED = "crashed"


def get_stall_minutes() -> float:
    """Effective threshold: env ``COMMANDER_STALL_MINUTES`` > setting > 30."""
    raw = os.environ.get("COMMANDER_STALL_MINUTES", "").strip()
    if not raw:
        try:
            from services.sprint_manager import settings_repo
            from services.sprint_manager.settings_schema import APP_CONFIG_KEY
            stored = settings_repo.get_setting_scoped("global", APP_CONFIG_KEY) or {}
            raw = stored.get("stall_minutes", "")
        except Exception:  # noqa: BLE001 — settings store unavailable: use default
            raw = ""
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return float(DEFAULT_STALL_MINUTES)
    return value if value > 0 else float(DEFAULT_STALL_MINUTES)


def heartbeat_path(run_id: str, repo_root: Path) -> Path:
    from services.sprint_manager.dispatch_runner import runtime_dir
    return runtime_dir(repo_root) / f"dispatch-{run_id}.heartbeat"


def touch_heartbeat(path: Path, now: Optional[float] = None) -> None:
    """Record activity. Never raises."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        if now is not None:
            os.utime(path, (now, now))
    except OSError:
        pass


def last_activity(path: Path, started_at: float) -> float:
    """Latest activity time: heartbeat mtime, never earlier than step start."""
    try:
        return max(started_at, path.stat().st_mtime)
    except OSError:
        return started_at


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True  # exists but not ours
    return True


def evaluate(*, last_activity_at: float, now: float, stall_minutes: float,
             process_alive: Optional[bool] = None) -> Optional[str]:
    """``"crashed"``, ``"stalled"`` or ``None`` for a running step.

    A missing process wins over silence; any activity inside the window means
    the step is not stalled.
    """
    if process_alive is False:
        return CRASHED
    if now - last_activity_at >= stall_minutes * 60:
        return STALLED
    return None


def check_step(*, heartbeat: Path, started_at: float, pid: Optional[int],
               stall_minutes: Optional[float] = None,
               clock: Callable[[], float]) -> Optional[str]:
    """Evaluate one running step against its heartbeat file and pid."""
    if stall_minutes is None:
        stall_minutes = get_stall_minutes()
    alive = pid_alive(pid) if pid else None
    return evaluate(
        last_activity_at=last_activity(heartbeat, started_at),
        now=clock(), stall_minutes=stall_minutes, process_alive=alive)
