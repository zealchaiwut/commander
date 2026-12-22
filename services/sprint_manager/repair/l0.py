"""L0 repairs: infra retry and gate-held recovery (#3018).

L0 is the cheapest repair level. ``infra`` failures are retried after a wait;
``gate_held`` failures get stale gate worktrees pruned and only the gate
re-run. Every attempt is logged as a repair action (kind ``infra`` / ``gate``,
not undoable). When the attempt limit is hit, the result says ``escalate`` so
the caller moves to the next level. Skipped when ``policy.repairs.L0`` is false.
"""
from __future__ import annotations

import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .classify import GATE_HELD, INFRA, Failure, classify

MAX_ATTEMPTS = 2
INFRA_WAIT_SECONDS = 120        # 2 min
RATE_LIMIT_WAIT_SECONDS = 900   # 429: 15 min

_RATE_LIMIT = re.compile(r"\b429\b|rate.?limit|too many requests", re.IGNORECASE)
_WORKTREE = re.compile(r"worktree add.*(failed|fatal)|failed to add worktree|fatal: .*worktree"
                       r"|already (checked out|registered).*worktree", re.IGNORECASE)


@dataclass
class L0Result:
    handled: bool        # L0 applied (or attempted) a repair for this failure
    recovered: bool      # the retried step / gate eventually succeeded
    escalate: bool       # limit reached or not recoverable at L0 -> next level
    attempts: int = 0
    skipped_reason: str = ""


def infra_wait_seconds(log_tail: str) -> int:
    return RATE_LIMIT_WAIT_SECONDS if _RATE_LIMIT.search(log_tail or "") else INFRA_WAIT_SECONDS


def cleanup_gate_worktrees(repo: Path) -> bool:
    """Prune dangling worktree metadata and remove stale gate worktrees."""
    repo = Path(repo)
    ok = True
    try:
        out = subprocess.run(["git", "-C", str(repo), "worktree", "list", "--porcelain"],
                             capture_output=True, text=True, timeout=60).stdout
        for line in out.splitlines():
            if line.startswith("worktree "):
                p = line[len("worktree "):]
                if "gate" in Path(p).name.lower() and Path(p).resolve() != repo.resolve():
                    r = subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", p],
                                       capture_output=True, text=True, timeout=60)
                    ok = ok and r.returncode == 0
        r = subprocess.run(["git", "-C", str(repo), "worktree", "prune"],
                           capture_output=True, text=True, timeout=60)
        ok = ok and r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
    return ok


def run_l0(
    failure: Failure,
    policy,
    *,
    retry_step: Callable[[], bool],
    rerun_gate: Callable[[], bool],
    cleanup: Callable[[], bool],
    log: Callable[..., object],
    sleep: Callable[[float], None] = time.sleep,
    failure_class: Optional[str] = None,
) -> L0Result:
    """Apply L0 repair for ``failure``.

    ``log`` is called as ``log(kind=..., action=..., ok=..., reversible=False, attempt=n)``
    once per attempt. Callers bind it to ``autopilot_runner.log_repair``.
    """
    if not policy.repairs.L0:
        return L0Result(False, False, False, skipped_reason="policy repairs.L0 is false")
    cls = failure_class or classify(failure)
    if cls == INFRA and _WORKTREE.search(failure.log_tail or ""):
        cls = GATE_HELD  # classifier calls these infra; the fix is worktree cleanup + gate re-run

    if cls == INFRA:
        wait = infra_wait_seconds(failure.log_tail)
        for n in range(1, MAX_ATTEMPTS + 1):
            sleep(wait)
            ok = bool(retry_step())
            log(kind="infra", action="infra_retry", ok=ok, reversible=False, attempt=n)
            if ok:
                return L0Result(True, True, False, n)
        return L0Result(True, False, True, MAX_ATTEMPTS)

    if cls == GATE_HELD:
        for n in range(1, MAX_ATTEMPTS + 1):
            cleanup()
            ok = bool(rerun_gate())  # gate only; the ticket is not sent back to the coder
            log(kind="gate", action="gate_recovery", ok=ok, reversible=False, attempt=n)
            if ok:
                return L0Result(True, True, False, n)
        return L0Result(True, False, True, MAX_ATTEMPTS)

    return L0Result(False, False, True, skipped_reason=f"not an L0 class: {cls}")
