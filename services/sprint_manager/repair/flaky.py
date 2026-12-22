"""L1 flaky detector (#3020).

A failing id is re-run ``RERUNS`` times in isolation on the branch under test.
Passing >= ``MIN_PASSES`` of those re-runs means the test is flaky: it is
quarantined with reason "flaky" (proof = the re-run logs), a follow-up issue is
filed, and the gate continues. 0-1 passes means not flaky; the id is returned in
``not_flaky`` so the repair ladder continues. Fixing the test is out of scope.

Reuses the quarantine file, harness runner and issue filer from ``l1``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional

from .l1 import (IssueFiler, Runner, default_runner, load_quarantine,
                 module_cluster, quarantine_path)

RERUNS = 3
MIN_PASSES = 2


@dataclass
class FlakyResult:
    handled: bool
    quarantined: list = field(default_factory=list)
    not_flaky: list = field(default_factory=list)   # continue the ladder
    capped: list = field(default_factory=list)      # flaky but over max_quarantines
    follow_ups: dict = field(default_factory=dict)  # cluster -> issue number
    proofs: dict = field(default_factory=dict)      # id -> proof dict
    skipped_reason: str = ""


def rerun_in_isolation(test_id: str, ref: str, *, runner: Optional[Runner] = None,
                       reruns: int = RERUNS) -> tuple:
    """Run one id ``reruns`` times alone. Returns (passes, [run records])."""
    run = runner or default_runner
    runs, passes = [], 0
    for n in range(1, reruns + 1):
        failed, run_id, log_path = run([test_id], ref)
        passed = test_id not in set(failed)
        passes += passed
        runs.append({"attempt": n, "passed": passed, "run_id": run_id, "log": log_path})
    return passes, runs


def run_flaky_detector(
    failed_ids: Iterable[str],
    ref: str,
    policy,
    *,
    repo: str,
    commander_dir: Path,
    runner: Optional[Runner] = None,
    issue_filer: IssueFiler,
    commit_file: Callable[[Path], object],
    log: Callable[..., object],
    quarantined_so_far: int = 0,
) -> FlakyResult:
    if not policy.repairs.L1:
        return FlakyResult(False, skipped_reason="policy repairs.L1 is false")
    ids = list(dict.fromkeys(failed_ids))
    if not ids:
        return FlakyResult(False, skipped_reason="no failing ids")

    res = FlakyResult(True)
    flaky = []
    for i in ids:
        passes, runs = rerun_in_isolation(i, ref, runner=runner)
        if passes >= MIN_PASSES:
            flaky.append(i)
            res.proofs[i] = {"commit": ref, "passes": passes, "reruns": RERUNS,
                             "runs": runs, "log": [r["log"] for r in runs]}
        else:
            res.not_flaky.append(i)

    path = quarantine_path(commander_dir, repo)
    data = load_quarantine(path)
    room = max(0, policy.max_quarantines_per_queue - quarantined_so_far)
    new = [i for i in flaky if i not in data]
    res.capped = new[room:]
    new = new[:room]
    if not new:
        log(kind="quarantine", action="flaky", ok=not res.capped, reversible=True,
            count=0, not_flaky=len(res.not_flaky))
        return res

    clusters: dict = {}
    for i in new:
        clusters.setdefault(module_cluster(i), []).append(i)
    for cluster, cids in clusters.items():
        res.follow_ups[cluster] = issue_filer(
            cluster, cids, {"commit": ref, "run_id": res.proofs[cids[0]]["runs"][0]["run_id"],
                            "log": res.proofs[cids[0]]["log"], "reason": "flaky"})
    for i in new:
        data[i] = {"reason": "flaky", "proof": res.proofs[i],
                   "follow_up_issue": res.follow_ups.get(module_cluster(i))}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    commit_file(path)
    res.quarantined = new
    log(kind="quarantine", action="flaky", ok=True, reversible=True, count=len(new),
        ids=new, summary="; ".join(f"{i}: passed {res.proofs[i]['passes']} of {RERUNS} re-runs "
                                   "→ quarantined as flaky" for i in new))
    return res
