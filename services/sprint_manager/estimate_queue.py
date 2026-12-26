"""Durable retry queue for failed ticket estimates (#3071).

A failed estimate is recorded here with its reason; a background worker retries
it when an ICA slot is free, up to ``MAX_ATTEMPTS`` times. The queue is a JSON
file under the commander dir, so it survives a dashboard restart.

Also home of :func:`run_estimator_subprocess`, which runs ``estimate_issue.py``
with a timeout that does **not** count time spent waiting for an ICA slot.
"""
from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

MAX_ATTEMPTS = 3
ESTIMATE_TIMEOUT_S = 240.0
MARK_WAITING = "[estimator-slot] waiting"
MARK_ACQUIRED = "[estimator-slot] acquired"

_lock = threading.Lock()


def queue_path() -> Path:
    from services.sprint_manager.commander_paths import discover_commander_dir
    d = discover_commander_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d / "estimate-queue.json"


def _key(issue: int, repo: str) -> str:
    return f"{repo}#{issue}"


def _load() -> dict:
    try:
        data = json.loads(queue_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    p = queue_path()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(p)


def record_failure(issue: int, repo: str, reason: str) -> dict:
    """Record a failed estimate attempt; queue a retry while attempts remain."""
    with _lock:
        data = _load()
        k = _key(issue, repo)
        e = data.get(k) or {"issue": issue, "repo": repo, "attempts": 0}
        e["attempts"] = int(e.get("attempts", 0)) + 1
        e["reason"] = (reason or "unknown error")[:300]
        e["retry_queued"] = e["attempts"] < MAX_ATTEMPTS
        e["updated_at"] = datetime.now(timezone.utc).isoformat()
        data[k] = e
        _save(data)
        return dict(e)


def record_success(issue: int, repo: str) -> None:
    with _lock:
        data = _load()
        if data.pop(_key(issue, repo), None) is not None:
            _save(data)


def get_entry(issue: int, repo: str) -> Optional[dict]:
    return _load().get(_key(issue, repo))


def pending() -> list[dict]:
    return [e for e in _load().values() if e.get("retry_queued")]


def status_text(entry: Optional[dict]) -> str:
    """Human tooltip: why the estimate failed and whether a retry is queued."""
    if not entry:
        return ""
    if entry.get("retry_queued"):
        tail = f"retry queued (attempt {entry['attempts']} of {MAX_ATTEMPTS} failed)"
    else:
        tail = f"no retry queued (gave up after {entry['attempts']} attempts)"
    return f"{entry.get('reason', 'estimate failed')} — {tail}"


def slot_free() -> bool:
    """True when an estimator could start now without waiting for an ICA slot."""
    from services.sprint_manager import llm_slots
    snap = llm_slots.snapshot()
    if snap["provider"] != "ica":
        return True
    return len(snap["in_use"]) < snap["cap"]


async def run_estimator_subprocess(
    cmd: list[str], timeout_s: float = ESTIMATE_TIMEOUT_S,
) -> tuple[int, str, str, bool]:
    """Run the estimator; return ``(returncode, stdout, stderr, timed_out)``.

    The timeout budget is paused while the child reports it is waiting for an
    ICA slot (``MARK_WAITING`` .. ``MARK_ACQUIRED`` on stderr).
    """
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    state = {"waiting": False, "t0": time.monotonic(), "spent": 0.0}
    err_lines: list[str] = []

    async def _read_err() -> None:
        assert proc.stderr is not None
        async for raw in proc.stderr:
            line = raw.decode("utf-8", errors="replace")
            err_lines.append(line)
            if MARK_WAITING in line and not state["waiting"]:
                state["spent"] += time.monotonic() - state["t0"]
                state["waiting"] = True
            elif MARK_ACQUIRED in line and state["waiting"]:
                state["waiting"] = False
                state["t0"] = time.monotonic()

    async def _read_out() -> bytes:
        assert proc.stdout is not None
        return await proc.stdout.read()

    out_t = asyncio.ensure_future(_read_out())
    err_t = asyncio.ensure_future(_read_err())
    timed_out = False
    while proc.returncode is None:
        try:
            await asyncio.wait_for(proc.wait(), timeout=1.0)
        except asyncio.TimeoutError:
            used = state["spent"] + (0 if state["waiting"] else time.monotonic() - state["t0"])
            if used >= timeout_s:
                timed_out = True
                proc.kill()
                await proc.wait()
    out = await out_t
    await err_t
    stderr = "".join(err_lines)
    marks = (MARK_WAITING, MARK_ACQUIRED)
    stderr = "\n".join(l for l in stderr.splitlines() if not l.startswith(marks))
    return proc.returncode or 0, out.decode("utf-8", errors="replace"), stderr, timed_out


async def retry_once(cmd_for: Callable[[int, str], list[str]],
                     on_success: Optional[Callable[[int, str], None]] = None) -> int:
    """Retry queued estimates while a slot is free. Returns how many ran."""
    ran = 0
    for e in pending():
        if not await asyncio.to_thread(slot_free):
            break
        issue, repo = int(e["issue"]), e["repo"]
        rc, _out, err, timed_out = await run_estimator_subprocess(cmd_for(issue, repo))
        ran += 1
        if rc == 0 and not timed_out:
            record_success(issue, repo)
            if on_success:
                on_success(issue, repo)
        else:
            reason = (f"estimation timed out after {int(ESTIMATE_TIMEOUT_S)}s"
                      if timed_out else f"estimator exited {rc}: {err.strip()[:200] or '(no output)'}")
            record_failure(issue, repo, reason)
    return ran


async def worker_loop(interval_s: float = 20.0, cmd_for: Optional[Callable] = None,
                      on_success: Optional[Callable] = None) -> None:
    script = Path(__file__).with_name("estimate_issue.py")

    def _cmd(issue: int, repo: str) -> list[str]:
        return [sys.executable, str(script), "--issue", str(issue), "--repo", repo,
                "--save-comment", "--save-label"]

    while True:
        try:
            await retry_once(cmd_for or _cmd, on_success)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 — never let the worker die
            pass
        await asyncio.sleep(interval_s)
