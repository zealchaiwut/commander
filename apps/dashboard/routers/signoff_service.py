"""Service logic for the sprint sign-off router (issue #862).

A planned sprint enters a "pending sign-off" governance gate that blocks
dispatch until an explicit approval is recorded. This module owns the two
state transitions out of that gate:

- ``approve_sprint`` — record the approver + ISO-8601 timestamp in plan.json,
  clear the pending gate, and append an activity-log entry.
- ``reject_sprint`` — dissolve the sprint (delete its GitHub label, which
  returns every ticket to the backlog), remove the local sprint files, and
  append a rejection entry to the activity log.

The durable sign-off state, project-root resolution, GitHub client, and the
activity-log writer all live in ``server.py``; this service reaches them
through a deferred import at request time (the same pattern as
``sprints_service``) to avoid the import-time circular dependency.
"""
from __future__ import annotations

import sys as _sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

# server.py is a top-level module on the dashboard path; make sure it resolves.
_DASHBOARD_ROOT = Path(__file__).resolve().parent.parent
if str(_DASHBOARD_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_DASHBOARD_ROOT))

from sprint_label_re import SPRINT_LABEL_RE  # noqa: E402

_SPRINT_LABEL_RE = SPRINT_LABEL_RE


def _server():
    """Deferred import of the monolith — safe at request time."""
    import server  # noqa: PLC0415 — intentional late import (see module docstring)
    return server


def _validate_label(sprint_label: str) -> None:
    if not _SPRINT_LABEL_RE.match(sprint_label):
        raise HTTPException(400, detail=f"Invalid sprint label: {sprint_label!r}")


def approve_sprint(project: str, sprint_label: str) -> dict:
    """Approve a pending sprint: clear the gate, stamp approver + timestamp."""
    _validate_label(sprint_label)
    srv = _server()
    project_root = srv._project_root_path(project)

    state = srv._sprint_signoff_state(project_root, sprint_label)
    if state == "approved":
        # Idempotent: a second approval is a no-op, not an error.
        plan = srv._read_plan_json(project_root, sprint_label) or {}
        signoff = plan.get("signoff", {})
        return {
            "ok": True, "state": "approved", "already_approved": True,
            "approver": signoff.get("approver"),
            "approved_at": signoff.get("approved_at"),
        }
    if state != "pending":
        raise HTTPException(
            409, detail=f"Sprint {sprint_label} is not awaiting sign-off",
        )

    approver = srv._dashboard_actor()
    approved_at = datetime.now(timezone.utc).isoformat()
    srv._sprint_signoff_set_approved(project_root, sprint_label, approver, approved_at)

    srv._emit_dashboard_event(
        project=project or "dashboard",
        type="sprint_signoff_approved",
        target=sprint_label,
        detail={
            "sprint_label": sprint_label,
            "approver": approver,
            "approved_at": approved_at,
        },
        action_id=str(uuid.uuid4()),
    )
    return {
        "ok": True, "state": "approved",
        "approver": approver, "approved_at": approved_at,
    }


def _split_unmerged(project_root, project: str, sprint_label: str, issues: list) -> tuple[list, list]:
    """Split UAT issues into (mergeable, unmerged) by checking git (#2963 AC4).

    Unmerged = no merge on origin/sprint/<label> nor origin/develop. When git
    cannot answer (no clone / fetch failure) the ticket is kept, not blocked.
    """
    from services.sprint_manager.ticket_verify import issue_merged_on_any  # noqa: PLC0415

    branches = [f"sprint/{sprint_label}", "develop"]
    ok, bad = [], []
    for iss in issues:
        title = iss.get("title", "") or ""
        if title.startswith("Sprint ") and title.endswith("Executive Summary"):
            ok.append(iss)
            continue
        if issue_merged_on_any(iss["number"], branches, project_root) is False:
            bad.append(iss)
        else:
            ok.append(iss)
    return ok, bad


_STATUS_TO_DROP = ("in-progress", "SIT", "UAT", "needs-rework", "need-rework", "blocked")


def collect_backlog_moves(sprint_label: str, project: str, uat_numbers: set, unmerged: list) -> list[dict]:
    """Open sprint-labelled tickets that sign-off will NOT close (#3070).

    Returns rows ``{number,title,url,labels,needs_rework}``: every open ticket
    carrying sprint-N/sprint-N.x except those being closed, plus unmerged UAT
    tickets (flagged ``needs_rework``).
    """
    import github_client as _gc  # noqa: PLC0415

    rows: dict[int, dict] = {}
    for i in unmerged:  # always moved + needs-rework, even if the listing below fails
        rows[i["number"]] = {**i, "sprint_labels": [sprint_label], "needs_rework": True}
    try:
        listed = _gc.list_open_sprint_labelled_issues(sprint_label, repo_name=project)
    except Exception:  # noqa: BLE001 — never block sign-off on a listing failure
        listed = []
    for iss in listed:
        if iss["number"] in uat_numbers or iss["number"] in rows:
            if iss["number"] in rows:
                rows[iss["number"]]["sprint_labels"] = iss["sprint_labels"]
            continue
        rows[iss["number"]] = {**iss, "needs_rework": False}
    return list(rows.values())


def apply_backlog_moves(project: str, rows: list[dict]) -> tuple[list[int], list[dict]]:
    import github_client as _gc  # noqa: PLC0415

    moved, errors = [], []
    for row in rows:
        try:
            drop = list(row.get("sprint_labels") or []) + list(_STATUS_TO_DROP)
            _gc.move_to_backlog(row["number"], remove=drop,
                                needs_rework=bool(row.get("needs_rework")), repo_name=project)
            moved.append(row["number"])
        except Exception as e:  # noqa: BLE001
            errors.append({"number": row["number"], "error": str(e)})
    return moved, errors


def _backlog_view(rows: list[dict]) -> list[dict]:
    return [{"number": r["number"], "title": r["title"], "url": r["url"],
             "needs_rework": bool(r.get("needs_rework"))} for r in rows]


def signoff_message(closed: int, moved: int) -> str:
    return f"Close {closed} ticket{'s' if closed != 1 else ''}, move {moved} to backlog"


RECONCILE_WINDOW_DAYS = 7
_reuse_reported: set[tuple[str, int]] = set()


def _parse_ts(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def reconcile_signed_off_labels(repo: str) -> list[int]:
    """Move leftover tickets carrying a signed-off sprint's label to the backlog (#3070 AC6, #3080).

    Called after each issues-mirror sync. Bounded: only sprints signed off within
    ``RECONCILE_WINDOW_DAYS`` are listed (an unknown sign-off time is kept in
    scope). A ticket created *after* sign-off is deliberate reuse of the label:
    it is left alone and reported once as ``sprint_label_reused``. Each move
    records a ``sprint_label_reverted`` event; failures a ``sprint_label_revert_failed``.
    """
    from datetime import timedelta  # noqa: PLC0415

    srv = _server()
    project_root = srv._project_root_path(repo)
    import github_client as _gc  # noqa: PLC0415

    signed = set(srv._locally_signed_off_sprint_labels(project_root))
    if not signed:
        return []
    now = datetime.now(timezone.utc)
    moved_all: list[int] = []
    for label in sorted(signed):
        signed_at = None
        read_plan = getattr(srv, "_read_plan_json", None)
        if read_plan:
            try:
                signed_at = _parse_ts((read_plan(project_root, label) or {}).get("ended_at"))
            except Exception:  # noqa: BLE001
                signed_at = None
        if signed_at and now - signed_at > timedelta(days=RECONCILE_WINDOW_DAYS):
            continue
        listed = _gc.list_open_sprint_labelled_issues(label, repo_name=repo)
        rows = []
        for r in listed:
            created = _parse_ts(r.get("createdAt"))
            if signed_at and created and created > signed_at:
                if (repo, r["number"]) not in _reuse_reported:
                    _reuse_reported.add((repo, r["number"]))
                    srv._emit_dashboard_event(
                        project=repo, type="sprint_label_reused", target=str(r["number"]),
                        detail={"sprint_label": label, "signed_off_at": signed_at.isoformat()},
                        action_id=str(uuid.uuid4()),
                    )
                continue
            rows.append(dict(r, needs_rework=False))
        if not rows:
            continue
        moved, errs = apply_backlog_moves(repo, rows)
        for num in moved:
            srv._emit_dashboard_event(
                project=repo, type="sprint_label_reverted", target=str(num),
                detail={"sprint_label": label, "moved_to": "backlog"},
                action_id=str(uuid.uuid4()),
            )
        if errs:
            srv._emit_dashboard_event(
                project=repo, type="sprint_label_revert_failed", target=label,
                detail={"sprint_label": label, "errors": errs},
                action_id=str(uuid.uuid4()),
            )
        moved_all += moved
    return moved_all


def uat_signoff_preview(project: str, sprint_label: str) -> dict:
    """Return what would be closed by a per-sprint UAT sign-off (dry run).

    Includes child sprint labels (sprint-N.1, .2, .3) per the sign-off contract.
    """
    _validate_label(sprint_label)
    srv = _server()
    project_root = srv._project_root_path(project)  # noqa: F841 (validates project exists)
    import github_client as _gc  # noqa: PLC0415
    issues = _gc.list_open_uat_issues_by_sprint_label(sprint_label, repo_name=project)
    issues, unmerged = _split_unmerged(project_root, project, sprint_label, issues)
    moves = collect_backlog_moves(sprint_label, project, {i["number"] for i in issues}, unmerged)
    return {
        "sprint_label": sprint_label,
        "count": len(issues),
        "move_to_backlog": _backlog_view(moves),
        "move_count": len(moves),
        "issues": [{"number": i["number"], "title": i["title"], "url": i["url"]} for i in issues],
        "skipped_unmerged": [
            {"number": i["number"], "title": i["title"], "url": i["url"]} for i in unmerged
        ],
        "child_labels_included": True,
    }


def uat_signoff_apply(project: str, sprint_label: str) -> dict:
    """Close all open UAT tickets for this sprint label (and child labels).

    Calls approve_issue on each ticket, which adds UAT-approved and closes it.
    Child sprint labels (sprint-N.1, .2, .3) are included.
    """
    _validate_label(sprint_label)
    srv = _server()
    project_root = srv._project_root_path(project)  # noqa: F841 (validates project exists)
    import github_client as _gc  # noqa: PLC0415
    issues = _gc.list_open_uat_issues_by_sprint_label(sprint_label, repo_name=project)
    issues, unmerged = _split_unmerged(project_root, project, sprint_label, issues)
    moves = collect_backlog_moves(sprint_label, project, {i["number"] for i in issues}, unmerged)
    approved = []
    errors = []
    for iss in issues:
        try:
            _gc.approve_issue(iss["number"], repo_name=project)
            approved.append(iss["number"])
        except Exception as e:  # noqa: BLE001
            errors.append({"number": iss["number"], "error": str(e)})
    moved, move_errors = apply_backlog_moves(project, moves)
    errors += move_errors

    srv._emit_dashboard_event(
        project=project or "dashboard",
        type="sprint_uat_signed_off",
        target=sprint_label,
        detail={
            "sprint_label": sprint_label,
            "approved": approved,
            "errors": errors,
            "skipped_unmerged": [i["number"] for i in unmerged],
            "moved_to_backlog": moved,
        },
        action_id=str(uuid.uuid4()),
    )
    return {
        "ok": not errors,
        "sprint_label": sprint_label,
        "approved": approved,
        "errors": errors,
        "count": len(approved),
        "moved_to_backlog": moved,
        "moved_count": len(moved),
        "message": signoff_message(len(approved), len(moved)),
        "skipped_unmerged": [
            {"number": i["number"], "title": i["title"], "url": i["url"]} for i in unmerged
        ],
        "child_labels_included": True,
    }


def reject_sprint(project: str, sprint_label: str) -> dict:
    """Reject a pending sprint: dissolve it and return tickets to the backlog."""
    _validate_label(sprint_label)
    srv = _server()
    project_root = srv._project_root_path(project)

    state = srv._sprint_signoff_state(project_root, sprint_label)
    if state != "pending":
        raise HTTPException(
            409, detail=f"Sprint {sprint_label} is not awaiting sign-off",
        )

    actor = srv._dashboard_actor()
    rejected_at = datetime.now(timezone.utc).isoformat()

    # Dissolve the sprint: deleting the GitHub label strips it from every open
    # ticket, returning them all to the backlog in one operation.
    try:
        srv.github_client.delete_label(sprint_label, repo_name=project)
    except Exception as e:  # noqa: BLE001 — surface GitHub failure to the caller
        raise HTTPException(502, detail=f"Failed to dissolve sprint: {e}")

    srv._sprint_signoff_cleanup_files(project_root, sprint_label)

    srv._emit_dashboard_event(
        project=project or "dashboard",
        type="sprint_signoff_rejected",
        target=sprint_label,
        detail={
            "sprint_label": sprint_label,
            "actor": actor,
            "rejected_at": rejected_at,
        },
        action_id=str(uuid.uuid4()),
    )
    return {"ok": True, "state": "rejected", "actor": actor, "rejected_at": rejected_at}
