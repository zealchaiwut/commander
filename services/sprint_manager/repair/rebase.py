"""L1 auto-rebase (#3021).

A sprint branch that is behind develop (``branch_behind``) is rebased onto
``origin/develop``. A clean rebase is pushed with ``--force-with-lease`` (the
sprint branch only) and the gate is re-run. A conflict aborts the rebase,
leaves the branch untouched and classifies the failure ``merge_conflict`` so
it goes to the fixer (CF3). develop / master / main are never force-pushed:
``push_sprint_branch`` refuses any non-``sprint/`` ref. Ticket branches are
out of scope.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .classify import MERGE_CONFLICT

PROTECTED = frozenset({"develop", "master", "main"})

# git(args) -> (returncode, combined output); args exclude the leading "git".
Git = Callable[[list], "tuple[int, str]"]


class ProtectedBranchError(ValueError):
    """Refused to rewrite a protected or non-sprint branch."""


@dataclass
class RebaseResult:
    handled: bool
    rebased: bool = False
    pushed: bool = False
    gate_ok: Optional[bool] = None
    classification: str = ""
    skipped_reason: str = ""


def make_git(repo: Path) -> Git:
    def git(args: list) -> tuple:
        r = subprocess.run(["git", "-C", str(repo), *args],
                           capture_output=True, text=True, timeout=600)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    return git


def _check_sprint_branch(branch: str) -> None:
    name = branch.removeprefix("refs/heads/")
    if name in PROTECTED or not name.startswith("sprint/"):
        raise ProtectedBranchError(f"refusing to force-push {branch!r}: sprint branches only")


def push_sprint_branch(git: Git, branch: str) -> bool:
    _check_sprint_branch(branch)
    rc, _ = git(["push", "--force-with-lease", "origin", f"{branch}:{branch}"])
    return rc == 0


def run_rebase(
    sprint_branch: str,
    policy,
    *,
    git: Git,
    rerun_gate: Callable[[], bool],
    log: Callable[..., object],
    base: str = "develop",
) -> RebaseResult:
    if not policy.repairs.L1:
        return RebaseResult(False, skipped_reason="policy repairs.L1 is false")
    _check_sprint_branch(sprint_branch)

    git(["fetch", "origin"])
    rc, _ = git(["checkout", sprint_branch])
    if rc != 0:
        log(kind="rebase", action="rebase", ok=False, reversible=False, reason="checkout_failed")
        return RebaseResult(True, skipped_reason="checkout failed")
    rc, _ = git(["rebase", f"origin/{base}"])
    if rc != 0:
        git(["rebase", "--abort"])
        log(kind="rebase", action="rebase", ok=False, reversible=False, reason=MERGE_CONFLICT)
        return RebaseResult(True, classification=MERGE_CONFLICT)

    if not push_sprint_branch(git, sprint_branch):
        log(kind="rebase", action="rebase", ok=False, reversible=False, reason="push_failed")
        return RebaseResult(True, rebased=True, skipped_reason="push failed")
    log(kind="rebase", action="rebase", ok=True, reversible=False, branch=sprint_branch, base=base)
    ok = bool(rerun_gate())
    return RebaseResult(True, rebased=True, pushed=True, gate_ok=ok)
