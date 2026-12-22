"""Failure classifier: map a failure to exactly one repair level (#3017).

Pure and deterministic (no ML). Rules are checked in priority order; the first
match wins. Anything unrecognised is ``ticket_code`` so a failure is never
silently ignored.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping, Optional

INFRA = "infra"
GATE_HELD = "gate_held"
PREEXISTING_FAILURES = "preexisting_failures"
FLAKY_SUSPECT = "flaky_suspect"
BRANCH_BEHIND = "branch_behind"
TICKET_CODE = "ticket_code"
SUITE_REGRESSION = "suite_regression"
MERGE_CONFLICT = "merge_conflict"
NEEDS_HUMAN = "needs_human"

CLASSES = (INFRA, GATE_HELD, PREEXISTING_FAILURES, FLAKY_SUSPECT, BRANCH_BEHIND,
           TICKET_CODE, SUITE_REGRESSION, MERGE_CONFLICT, NEEDS_HUMAN)


@dataclass(frozen=True)
class Failure:
    step: str = ""                      # coder | tester | finish | ...
    exit_code: Optional[int] = None
    log_tail: str = ""
    gate_result: Optional[Mapping[str, Any]] = None


def _rx(*pats: str) -> re.Pattern:
    return re.compile("|".join(pats), re.IGNORECASE)


_NEEDS_HUMAN = _rx(
    r"username for 'https?://", r"password for ", r"authentication failed",
    r"could not read (username|password)", r"permission denied \(publickey\)",
    r"terminal prompts disabled", r"please run .*(login|auth)", r"enter passphrase",
    r"not logged in", r"gh auth login", r"invalid api key", r"credential",
)
_MERGE_CONFLICT = _rx(r"CONFLICT \(", r"automatic merge failed",
                      r"merge conflict", r"fix conflicts and then commit")
_INFRA = _rx(
    r"no output or heartbeat", r"heartbeat (expired|timeout)", r"\b429\b",
    r"rate.?limit", r"too many requests", r"overloaded", r"\b50[234]\b",
    r"fatal: .*worktree", r"worktree add.*(failed|fatal)", r"failed to add worktree",
    r"already (checked out|registered).*worktree", r"connection (reset|refused|timed out)",
    r"timed out", r"temporary failure in name resolution", r"no space left on device",
    r"\bECONNRESET\b", r"\bETIMEDOUT\b",
)
_NO_TESTS = _rx(r"\b0 tests? collected", r"no tests ran", r"collected 0 items")
_BRANCH_BEHIND = _rx(r"branch is behind", r"non-fast-forward", r"updates were rejected",
                     r"tip of your current branch is behind", r"stale (sprint )?branch",
                     r"behind origin")
_FLAKY = _rx(r"\bflaky\b", r"passed on (re)?run", r"rerun(s)? passed", r"intermittent")
_PYTEST_FAIL = _rx(r"\d+ failed", r"FAILED tests/", r"short test summary info",
                   r"AssertionError", r"\bE\s{3}")


def _gate(f: Failure) -> Mapping[str, Any]:
    return f.gate_result or {}


def classify(failure: Failure) -> str:
    """Return exactly one class from ``CLASSES`` for ``failure``."""
    log = failure.log_tail or ""
    g = _gate(failure)
    kind = str(g.get("kind") or g.get("reason") or "").lower()

    if _NEEDS_HUMAN.search(log):
        return NEEDS_HUMAN
    if _MERGE_CONFLICT.search(log) or kind == "merge_conflict":
        return MERGE_CONFLICT
    if _INFRA.search(log):
        return INFRA
    if kind in ("held", "gate_held") or g.get("held") is True:
        return GATE_HELD
    if _NO_TESTS.search(log):
        # Nothing was collected: environment/gate problem, not ticket code.
        return GATE_HELD
    if _BRANCH_BEHIND.search(log) or kind == "branch_behind":
        return BRANCH_BEHIND

    new_failures = g.get("new_failures")
    if new_failures is None and "new_failures" not in g:
        pass
    elif new_failures:
        return SUITE_REGRESSION
    elif g.get("baseline_failures") or g.get("preexisting"):
        return PREEXISTING_FAILURES
    if kind in ("suite_regression", "baseline_delta"):
        return SUITE_REGRESSION
    if kind == "preexisting_failures":
        return PREEXISTING_FAILURES
    if _FLAKY.search(log) or g.get("flaky") is True:
        return FLAKY_SUSPECT
    if _PYTEST_FAIL.search(log):
        return TICKET_CODE
    return TICKET_CODE
