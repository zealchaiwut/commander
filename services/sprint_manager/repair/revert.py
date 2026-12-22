"""CF2 revert the culprit ticket and continue (#3024).

Given the CF1 culprit, revert its merge commit on the sprint branch and re-run
the failing test ids. Green -> the ticket is parked (``needs-human`` label plus
a comment with the failing ids and log) so the sprint can continue to merge.
Still red -> the revert is rolled back (the culprit was not the whole story).
At most ``policy.max_reverts_per_sprint`` reverts per sprint; beyond that the
sprint fails. Both the revert and the park are logged to the RP6 audit log
(undoable) and the parked ticket is returned for ``ap.parked``.
Fixing the culprit ticket is out of scope.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .culprit import CulpritResult, Git

NEEDS_HUMAN = "needs-human"
# runner(test_ids, commit) -> (failing ids, run_id, log path)
Runner = Callable[[list, str], tuple]


@dataclass
class RevertResult:
    reverted: bool = False
    sprint_failed: bool = False
    parked: list = field(default_factory=list)      # ticket numbers for ap.parked
    revert_commit: str = ""
    reason: str = ""
    action_ids: list = field(default_factory=list)


def _default_label(ticket: int, repo: str, body: str) -> None:
    import github_client  # noqa: PLC0415
    github_client.update_labels(ticket, [NEEDS_HUMAN], [], repo_name=repo)
    github_client.add_comment(ticket, body, repo_name=repo)


def _default_record(*args, **kw) -> int:
    from . import audit  # noqa: PLC0415
    return audit.record(*args, **kw)


def revert_culprit(
    culprit: CulpritResult,
    failing_ids,
    *,
    policy,
    git: Git,
    runner: Runner,
    repo: str,
    repo_path: str,
    sprint: str,
    autopilot_id: str = "",
    draft_sprint: str = "",
    reverts_so_far: int = 0,
    park: Optional[Callable[[int, str, str], object]] = None,
    record: Optional[Callable[..., int]] = None,
    log: Optional[Callable[..., object]] = None,
) -> RevertResult:
    res = RevertResult()
    ids = list(dict.fromkeys(failing_ids))
    if not culprit.resolved or not culprit.culprit or not culprit.commit:
        res.reason = "no culprit ticket to revert"
        return res
    if not policy.repairs.L2:
        res.reason = "policy repairs.L2 is false"
        return res
    if reverts_so_far >= policy.max_reverts_per_sprint:
        res.sprint_failed = True
        res.reason = f"max_reverts_per_sprint ({policy.max_reverts_per_sprint}) reached"
        if log:
            log(kind="revert", action="capped", ok=False, reversible=False, reason=res.reason)
        return res

    ticket, sha = culprit.culprit, culprit.commit
    rc, before = git(["rev-parse", "HEAD"])
    if rc != 0:
        raise RuntimeError(f"git rev-parse failed: {before.strip()[:200]}")
    before = before.strip()
    rc, out = git(["revert", "-m", "1", "--no-edit", sha])
    if rc != 0:
        git(["revert", "--abort"])
        res.reason = f"revert failed: {out.strip()[:200]}"
        res.sprint_failed = True
        return res
    _, head = git(["rev-parse", "HEAD"])
    head = head.strip()

    failed, run_id, log_path = runner(ids, head)
    still = [i for i in ids if i in set(failed)]
    if still:
        # Culprit was not the (only) cause: drop our unpushed revert commit.
        git(["reset", "--hard", before])
        res.reason = f"still failing after reverting #{ticket}: {len(still)} test(s)"
        if log:
            log(kind="revert", action="rolled_back", ok=False, reversible=False,
                ticket=ticket, reason=res.reason)
        return res

    rec = record or _default_record
    body = (f"Parked by autopilot: reverting this ticket's merge ({sha[:10]}) on {sprint} "
            f"made the suite green again.\n\nFailing test ids:\n"
            + "\n".join(f"- `{i}`" for i in ids) + f"\n\nGate log: {log_path or 'n/a'} (run {run_id})")
    (park or (lambda t, r, b: _default_label(t, r, b)))(ticket, repo, body)

    evidence = [log_path] if log_path else []
    res.action_ids.append(rec(
        autopilot_id, repo, sprint, "L2", "revert", ticket=ticket, commit_sha=head,
        evidence_links=evidence,
        detail={"repo_path": repo_path, "reverted_merge": sha, "failing_ids": ids,
                "run_id": run_id}))
    res.action_ids.append(rec(
        autopilot_id, repo, sprint, "L2", "park", ticket=ticket, evidence_links=evidence,
        detail={"draft_sprint": draft_sprint, "label": NEEDS_HUMAN, "failing_ids": ids,
                "log": log_path}))
    res.reverted, res.revert_commit = True, head
    res.parked = [ticket]
    res.reason = f"reverted #{ticket}; suite green; ticket parked"
    if log:
        log(kind="revert", action="revert", ok=True, reversible=True, ticket=ticket,
            commit=head)
    return res
