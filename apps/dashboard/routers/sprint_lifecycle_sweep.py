"""Lifecycle sweep: mark finished sprints completed (issue #2992).

A sprint with 0 open tickets is completed when ANY of:
  * its sprint branch (or its lineage base branch) is a merged PR head,
  * its sprint branch has no commits that develop lacks,
  * it ended more than 7 days ago.

Reads the local issues mirror and (cached) merged-PR heads; writes only to the
local DB. It never writes to GitHub.
"""
from __future__ import annotations

import logging
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)

STALE_AFTER = timedelta(days=7)
_SWEEPABLE = {"ready_to_merge", "needs_rework", "partial_finished"}


def _parse_ts(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _open_sprint_labels(repo: str) -> set[str]:
    import db  # noqa: PLC0415
    out: set[str] = set()
    for iss in db.get_mirrored_issues(repo, state="open"):
        for lb in iss.get("labels") or []:
            name = lb.get("name", "") if isinstance(lb, dict) else str(lb)
            if name.startswith("sprint-"):
                out.add(name)
    return out


def _merged_branches(repo: str) -> set[str]:
    try:
        import github_client as gh  # noqa: PLC0415
        return set(gh.list_merged_sprint_branches(repo_name=repo) or set())
    except Exception:
        return set()


def _clone_root(repo: str) -> Path | None:
    try:
        from routers.docs_service import resolve_clone_root  # noqa: PLC0415
        return resolve_clone_root(repo)
    except Exception:
        return None


def _git_has_unmerged(repo: str, label: str) -> bool | None:
    """True/False when git can answer; None when it cannot (never complete on doubt)."""
    root = _clone_root(repo)
    if root is None:
        return None
    try:
        r = subprocess.run(
            ["git", "-C", str(root), "rev-list", "--count",
             f"origin/develop..origin/sprint/{label}"],
            capture_output=True, text=True, timeout=30,
        )
        if r.returncode != 0:
            return None
        return int(r.stdout.strip() or "0") > 0
    except Exception:
        return None


def sweep_project(
    repo: str,
    *,
    now: datetime | None = None,
    dry_run: bool = False,
    merged_branches: Callable[[str], set[str]] | None = None,
    has_unmerged: Callable[[str, str], bool | None] | None = None,
) -> list[str]:
    """Complete finished sprints of *repo*; returns the labels completed."""
    import db  # noqa: PLC0415
    from routers.sprint_reconcile_service import _parse_sprint_label  # noqa: PLC0415

    now = now or datetime.now(timezone.utc)
    open_labels = _open_sprint_labels(repo)
    merged = (merged_branches or _merged_branches)(repo)
    unmerged_fn = has_unmerged or _git_has_unmerged
    done: list[str] = []
    for row in db.list_sprints_lifecycle():
        label = row.get("label") or ""
        if (row.get("project") or "") != repo:
            continue
        if (row.get("state") or "").lower() not in _SWEEPABLE:
            continue
        if label in open_labels:
            continue
        base, _ = _parse_sprint_label(label)
        reason = None
        if f"sprint/{label}" in merged or (base and f"sprint/{base}" in merged):
            reason = "branch_merged"
        elif unmerged_fn(repo, label) is False:
            reason = "no_unmerged_commits"
        else:
            ended = _parse_ts(row.get("ended_at"))
            if ended and now - ended > STALE_AFTER:
                reason = "ended_over_7d"
        if not reason:
            continue
        if dry_run:
            done.append(label)
            continue
        res = db.transition_sprint_state(
            label, "completed", actor="reconcile",
            end_reason=f"lifecycle_sweep:{reason}", project=repo,
            ended_at=row.get("ended_at"),
        )
        if getattr(res, "accepted", False):
            done.append(label)
            logger.info("[lifecycle-sweep] %s %s completed (%s)", repo, label, reason)
    return done


def sweep_all_projects(**kw) -> dict[str, list[str]]:
    import projects as projects_module  # noqa: PLC0415
    out: dict[str, list[str]] = {}
    for proj in projects_module.load_projects():
        repo = proj.get("repo")
        if not repo:
            continue
        try:
            out[repo] = sweep_project(repo, **kw)
        except Exception as exc:
            logger.warning("[lifecycle-sweep] %s failed: %s", repo, exc)
    return out
