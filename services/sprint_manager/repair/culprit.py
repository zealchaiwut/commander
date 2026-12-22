"""CF1 culprit finder for sprint-end suite regressions (#3023).

On ``suite_regression`` bisect the sprint branch's per-ticket merge commits
(first-parent merges over ``base..sprint``), re-running only the newly failing
test ids through the shared harness (``scripts/run_suite.py``), to find the
first merge at which they fail. Runs in a throwaway worktree under a 20 min
deadline; a timeout is *unresolved*. No culprit (ids pass at the tip, or fail
already at the base) means an environment problem, so the failure is
reclassified rather than blamed on a ticket. Bisecting inside a ticket's own
commits is out of scope.
"""
from __future__ import annotations

import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .classify import GATE_HELD, SUITE_REGRESSION
from .l1 import default_runner

TIME_LIMIT_S = 20 * 60
NONE = "none"

# git(args) -> (returncode, output); args exclude the leading "git".
Git = Callable[[list], "tuple[int, str]"]
# runner(test_ids, commit, worktree) -> ids failing at that commit
CommitRunner = Callable[[list, str, Path], set]

_ISSUE = re.compile(r"issue #(\d+)|feature/(\d+)-")


@dataclass
class Merge:
    sha: str
    subject: str
    ticket: Optional[int]


@dataclass
class CulpritResult:
    culprit: Optional[int] = None      # ticket number, None when not found
    culprit_label: str = NONE          # "#N" or "none"
    commit: str = ""
    resolved: bool = True
    classification: str = SUITE_REGRESSION
    reason: str = ""
    runs: int = 0
    evidence: dict = field(default_factory=dict)


class _Timeout(Exception):
    pass


def ticket_of(subject: str) -> Optional[int]:
    m = _ISSUE.search(subject)
    return int(m.group(1) or m.group(2)) if m else None


def list_merges(git: Git, base: str, sprint_branch: str) -> list:
    """Per-ticket merge commits on the sprint branch, oldest first."""
    rc, out = git(["log", "--first-parent", "--merges", "--reverse",
                   "--format=%H%x09%s", f"{base}..{sprint_branch}"])
    if rc != 0:
        raise RuntimeError(f"git log failed: {out.strip()[:200]}")
    merges = []
    for line in out.splitlines():
        sha, _, subj = line.partition("\t")
        if sha:
            merges.append(Merge(sha, subj, ticket_of(subj)))
    return merges


def default_commit_runner(repo_root: Path) -> CommitRunner:
    def run(ids: list, commit: str, worktree: Path) -> set:
        failed, _run_id, _log = default_runner(ids, commit, repo_root=worktree)
        return failed
    return run


def find_culprit(
    failing_ids,
    sprint_branch: str,
    *,
    git: Git,
    runner: CommitRunner,
    repo: Optional[Path] = None,
    base: str = "origin/develop",
    time_limit: float = TIME_LIMIT_S,
    clock: Callable[[], float] = time.monotonic,
    log: Optional[Callable[..., object]] = None,
) -> CulpritResult:
    ids = list(dict.fromkeys(failing_ids))
    res = CulpritResult()
    if not ids:
        return CulpritResult(classification=GATE_HELD, reason="no failing ids")
    deadline = clock() + time_limit
    wt = Path(tempfile.mkdtemp(prefix="culprit-wt-"))
    added = False

    def fails_at(commit: str) -> bool:
        if clock() >= deadline:
            raise _Timeout()
        res.runs += 1
        failed = runner(ids, commit, wt)
        res.evidence[commit] = sorted(set(failed) & set(ids))
        return bool(set(failed) & set(ids))

    try:
        merges = list_merges(git, base, sprint_branch)
        rc, out = git(["worktree", "add", "--detach", str(wt), sprint_branch])
        if rc != 0:
            raise RuntimeError(f"worktree add failed: {out.strip()[:200]}")
        added = True
        if not merges or not fails_at(merges[-1].sha):
            # Not reproducible on the sprint tip: environment, not a ticket.
            res.classification, res.reason = GATE_HELD, "not reproducible at sprint tip"
        else:
            lo, hi = 0, len(merges) - 1          # first failing merge is in [lo, hi]
            while lo < hi:
                mid = (lo + hi) // 2
                if fails_at(merges[mid].sha):
                    hi = mid
                else:
                    lo = mid + 1
            first = merges[lo]
            if lo == 0 and fails_at(base):
                res.classification, res.reason = GATE_HELD, "fails at base: environment"
            else:
                res.culprit, res.commit = first.ticket, first.sha
                res.culprit_label = f"#{first.ticket}" if first.ticket else NONE
                res.reason = first.subject
    except _Timeout:
        res.resolved, res.reason = False, f"timeout after {int(time_limit)}s"
        res.classification = SUITE_REGRESSION
    finally:
        if added:
            git(["worktree", "remove", "--force", str(wt)])
        shutil.rmtree(wt, ignore_errors=True)
    if log:
        log(kind="culprit", action="bisect", ok=res.resolved, reversible=False,
            culprit=res.culprit_label, reason=res.reason, runs=res.runs)
    return res
