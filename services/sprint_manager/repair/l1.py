"""L1 repair: baseline verifier and quarantine with proof (#3019).

Only failures *proven* to exist on the sprint's base develop commit are
quarantined. ``verify_preexisting`` re-runs the failing ids on that commit via
the shared harness (``scripts/run_suite.py``); ids failing on BOTH branch and
base go to ``.commander/baselines/<repo>.quarantine.json`` with proof. An id
failing only on the branch is a regression (ticket_code / suite_regression)
and is never quarantined. Tests are never deleted or edited.

The harness, issue filer and committer are injected so this module is pure and
testable; ``default_runner`` shells out to ``scripts/run_suite.py``.
"""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional

from .classify import SUITE_REGRESSION, TICKET_CODE

# runner(test_ids, commit) -> (ids failing on commit, run_id, log_path)
Runner = Callable[[list, str], "tuple[set, str, str]"]
# issue_filer(cluster, ids, proof) -> issue number
IssueFiler = Callable[[str, list, dict], Optional[int]]


class HarnessMissing(RuntimeError):
    """scripts/run_suite.py (G1/G6 shared harness) does not exist yet."""


@dataclass
class L1Result:
    handled: bool
    quarantined: list = field(default_factory=list)
    regressions: list = field(default_factory=list)   # failed on branch only
    capped: list = field(default_factory=list)         # skipped by max_quarantines
    follow_ups: dict = field(default_factory=dict)     # cluster -> issue number
    classification: str = ""
    skipped_reason: str = ""


def quarantine_path(commander_dir: Path, repo: str) -> Path:
    return Path(commander_dir) / "baselines" / f"{repo.replace('/', '-')}.quarantine.json"


def load_quarantine(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def module_cluster(test_id: str) -> str:
    """Cluster key: the test module (file part of a pytest node id)."""
    return test_id.split("::", 1)[0]


def default_runner(test_ids: list, commit: str, *, repo_root: Path = Path(".")) -> tuple:
    script = Path(repo_root) / "scripts" / "run_suite.py"
    if not script.exists():
        raise HarnessMissing("scripts/run_suite.py not found (G1/G6 prerequisite)")
    r = subprocess.run(
        [sys.executable, str(script), "--ref", commit, "--json", *test_ids],
        capture_output=True, text=True, cwd=str(repo_root))
    try:
        out = json.loads(r.stdout)
    except ValueError:
        raise RuntimeError(f"run_suite.py produced no JSON (exit {r.returncode})")
    return set(out.get("failed", [])), str(out.get("run_id", "")), str(out.get("log", ""))


def verify_preexisting(test_ids: Iterable[str], commit: str, *,
                       runner: Optional[Runner] = None) -> tuple:
    """Run ``test_ids`` on ``commit``; return (ids failing there too, run_id, log)."""
    ids = list(dict.fromkeys(test_ids))
    run = runner or default_runner
    failed, run_id, log = run(ids, commit)
    return [i for i in ids if i in failed], run_id, log


def run_l1(
    branch_failed_ids: Iterable[str],
    base_commit: str,
    policy,
    *,
    repo: str,
    commander_dir: Path,
    runner: Optional[Runner] = None,
    issue_filer: IssueFiler,
    commit_file: Callable[[Path], object],
    log: Callable[..., object],
    quarantined_so_far: int = 0,
) -> L1Result:
    if not policy.repairs.L1:
        return L1Result(False, skipped_reason="policy repairs.L1 is false")
    ids = list(dict.fromkeys(branch_failed_ids))
    if not ids:
        return L1Result(False, skipped_reason="no failing ids")

    both, run_id, log_path = verify_preexisting(ids, base_commit, runner=runner)
    res = L1Result(True)
    res.regressions = [i for i in ids if i not in set(both)]
    if res.regressions:
        res.classification = SUITE_REGRESSION if len(res.regressions) > 1 else TICKET_CODE

    path = quarantine_path(commander_dir, repo)
    data = load_quarantine(path)
    room = max(0, policy.max_quarantines_per_queue - quarantined_so_far)
    new = [i for i in both if i not in data]
    res.capped = new[room:]
    new = new[:room]
    if not new:
        log(kind="quarantine", action="quarantine", ok=bool(both) and not res.capped,
            reversible=True, count=0, run_id=run_id)
        return res

    proof = {"commit": base_commit, "run_id": run_id, "log": log_path}
    clusters: dict = {}
    for i in new:
        clusters.setdefault(module_cluster(i), []).append(i)
    for cluster, cids in clusters.items():
        res.follow_ups[cluster] = issue_filer(cluster, cids, proof)
    for i in new:
        data[i] = {"reason": "preexisting", "proof": dict(proof),
                   "follow_up_issue": res.follow_ups.get(module_cluster(i))}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    commit_file(path)
    res.quarantined = new
    log(kind="quarantine", action="quarantine", ok=True, reversible=True,
        count=len(new), run_id=run_id, ids=new, quarantine_file=str(path),
        evidence_links=[log_path] if log_path else [])
    return res


def followup_issue_body(cluster: str, ids: list, proof: dict) -> str:
    """Follow-up issue body in the feature.md template format."""
    ac = "\n".join(f"- [ ] `{i}` passes on develop and is removed from the quarantine file"
                   for i in ids)
    return (f"## What & Why\nThese tests in `{cluster}` fail on develop (commit "
            f"`{proof.get('commit')}`, run `{proof.get('run_id')}`), so they were "
            f"quarantined with proof. Fix them.\n\n## Acceptance Criteria\n{ac}\n\n"
            f"## UAT Test Steps\n1. Run the listed tests on develop. Expected: pass.\n\n"
            f"## Out of Scope\n- Deleting tests.\n")


def default_issue_filer(repo_root: Path, repo: str) -> IssueFiler:
    """File one follow-up per cluster via scripts/create_ticket.py (labels test-debt, follow-up)."""
    def _file(cluster: str, ids: list, proof: dict) -> Optional[int]:
        import os
        r = subprocess.run(
            [sys.executable, str(Path(repo_root) / "scripts" / "create_ticket.py"),
             "--title", f"Fix pre-existing failing tests in {cluster}",
             "--body", followup_issue_body(cluster, ids, proof),
             "--labels", "test-debt,follow-up"],
            capture_output=True, text=True, env={**os.environ, "GITHUB_REPO": repo})
        tail = (r.stdout.strip().rsplit("/", 1)[-1] if r.returncode == 0 else "")
        return int(tail) if tail.isdigit() else None
    return _file
