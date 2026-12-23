"""L2 ticket retry ladder inside autopilot (#3026).

For a ``ticket_code`` failure, use the existing retries in a fixed order before
parking: tester-only retry once -> whole-ticket retry once (child sprint via
retry-child, run immediately inside the queue) -> park. The order comes from
``policy.retry_ladder`` (flags, not code). The initial failure counts as
attempt 1; ``policy.max_attempts_per_ticket`` caps total attempts. A
``needs_human`` failure parks immediately with its reason. Skipped entirely when
``policy.repairs.L2`` is false. New retry types are out of scope.

Boundaries are injected so the ladder is testable without GitHub or agents:
``retry_tester(ticket) -> bool`` and ``retry_whole(ticket) -> bool`` return True
when the ticket passes; ``park(ticket, reason)`` parks it (ap.parked).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from .classify import NEEDS_HUMAN, TICKET_CODE, Failure, classify

STEP_TESTER_ONLY = "tester_only"
STEP_WHOLE_TICKET = "whole_ticket"


@dataclass
class LadderResult:
    handled: bool = False        # False -> L2 did not act (skipped / other class)
    passed: bool = False
    parked: bool = False
    attempts: int = 1            # includes the original failed attempt
    steps: list = field(default_factory=list)   # steps actually tried
    reason: str = ""


def run_ladder(
    ticket: int,
    failure: Failure,
    *,
    policy,
    retry_tester: Callable[[int], bool],
    retry_whole: Callable[[int], bool],
    park: Callable[[int, str], object],
    log: Optional[Callable[..., object]] = None,
    classification: Optional[str] = None,
) -> LadderResult:
    res = LadderResult()
    if not policy.repairs.L2:
        res.reason = "policy repairs.L2 is false"
        return res
    cls = classification or classify(failure)
    if cls == NEEDS_HUMAN:
        reason = f"needs_human: {(failure.log_tail or '').strip()[-200:] or 'human action required'}"
        park(ticket, reason)
        res.handled = res.parked = True
        res.reason = reason
        if log:
            log(kind="park", action="park", ok=True, ticket=ticket, reason=reason)
        return res
    if cls != TICKET_CODE:
        res.reason = f"class {cls} is not handled by the L2 ticket ladder"
        return res

    res.handled = True
    runners = {STEP_TESTER_ONLY: retry_tester, STEP_WHOLE_TICKET: retry_whole}
    for step in policy.retry_ladder:
        if res.attempts >= policy.max_attempts_per_ticket:
            res.reason = f"max_attempts_per_ticket ({policy.max_attempts_per_ticket}) reached"
            break
        res.attempts += 1
        res.steps.append(step)
        ok = bool(runners[step](ticket))
        if log:
            log(kind="retry", action=step, ok=ok, ticket=ticket, attempt=res.attempts)
        if ok:
            res.passed = True
            res.reason = f"passed on {step} retry"
            return res
    if not res.reason:
        res.reason = "retry ladder exhausted"
    park(ticket, res.reason)
    res.parked = True
    if log:
        log(kind="park", action="park", ok=True, ticket=ticket, reason=res.reason)
    return res
