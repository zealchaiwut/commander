"""One resolver for "what state is this sprint in, and is it on the board?" (#2852).

Board, History, /api/status and /api/sidebar each used to derive sprint state
their own way, so a running sprint could show as draft on the board while the
sidebar counted it elsewhere. They all call :func:`resolve_sprint_state` now.

Sources, all local — no ``gh`` and no ``git`` call is ever made here:

* live runs: ``dispatch-*.json``, ``overnight-*.json`` and
  ``overnight-queue-*.json`` under ``.commander/runtime`` (the files
  ``/api/status`` reads);
* open ticket data: the GitHub issues mirror (``db.get_mirrored_issues``);
* lifecycle: the sprints table row (``db.get_sprint``).

``running`` is true for a live run, or when the DB lifecycle still says
``running`` (legacy orchestrator sprints with a plan.json/PID but no runtime file).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Optional

# A never-ran sprint with no open tickets is dropped once older than this (#2853).
HIDE_AFTER = timedelta(hours=24)

_ACTIVE_OVERNIGHT = frozenset({"queued", "dispatching", "retrying"})
_ACTIVE_QUEUE = frozenset({"queued", "running"})
_NON_WORK_LABELS = frozenset({"sprint-summary"})

# Lifecycle (db.canonical_lifecycle) -> resolver state, for a sprint not running.
_LIFECYCLE_TO_STATE = {
    "ready_to_merge": "needs_signoff",
    "completed": "completed",
    "deleted": "hidden",
    "needs_rework": "ready",
    "failed": "ready",
    "partial_finished": "ready",
}


def _label_names(issue: dict) -> set[str]:
    out: set[str] = set()
    for lbl in issue.get("labels") or []:
        name = lbl.get("name") if isinstance(lbl, dict) else lbl
        if name:
            out.add(str(name))
    return out


def _same_repo(a: str, b: str) -> bool:
    a, b = (a or "").strip(), (b or "").strip()
    return bool(a and b) and (a == b or a.split("/")[-1] == b.split("/")[-1])


def running_sprints(project: Optional[str] = None, repo_root: Optional[Path] = None) -> list[dict]:
    """Live runs as ``[{project, sprint_label, pid, source, run_id, started_at}]``.

    ``project`` (owner/repo) narrows the result. Reads runtime JSON only.
    """
    from services.sprint_manager.dispatch_runner import (  # noqa: PLC0415
        _COMMANDER_ROOT, list_dispatch_runs, runtime_dir)

    roots = [_COMMANDER_ROOT]
    if repo_root is not None and Path(repo_root) not in roots:
        roots.append(Path(repo_root))

    out: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(repo: str, label: str, source: str, run_id=None, started_at=None,
            provider=None) -> None:
        if not repo or not label or (repo, label) in seen:
            return
        if project and not _same_repo(repo, project):
            return
        seen.add((repo, label))
        out.append({"project": repo, "sprint_label": label, "pid": None,
                    "source": source, "run_id": run_id, "started_at": started_at,
                    "provider": provider})

    for root in roots:
        for run in list_dispatch_runs(root):
            add(run.get("repo") or "", run.get("sprint_label") or "", "dispatch",
                run.get("run_id"), run.get("started_at"), run.get("provider"))
        rt = runtime_dir(root)
        if not rt.is_dir():
            continue
        for path in sorted(rt.glob("overnight-*.json")):
            if path.name.startswith("overnight-queue-"):
                continue
            data = _load(path)
            if data.get("status") in _ACTIVE_OVERNIGHT:
                add(data.get("repo") or "", data.get("sprint_label") or "", "overnight",
                    data.get("overnight_id"), data.get("started_at"))
        for path in sorted(rt.glob("overnight-queue-*.json")):
            rec = _load(path)
            if rec.get("state") not in _ACTIVE_QUEUE or not rec.get("queue_id"):
                continue
            try:
                from services.sprint_manager.overnight_queue_service import queue_view  # noqa: PLC0415
                view = queue_view(rec, root)
            except Exception:
                continue
            for s in view.get("sprints") or []:
                if s.get("status") == "running":
                    add(rec.get("project") or "", s.get("sprint") or "", "queue",
                        rec.get("queue_id"), rec.get("created_at"))
    return out


def _load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _open_ticket_count(label: str, issues: Iterable[dict]) -> int:
    n = 0
    for iss in issues:
        if str(iss.get("state", "open")).lower() != "open":
            continue
        names = _label_names(iss)
        if label in names and not (_NON_WORK_LABELS & names):
            n += 1
    return n


def uat_waiting_count(label: str, open_issues: Iterable[dict]) -> int:
    """Open tickets of ``label`` sitting at UAT (the "waiting for sign-off" rule).

    The one predicate Plan and Overview share (#3056): a sprint with a count > 0
    that is not running/completed is waiting for sign-off, whatever its DB
    lifecycle says (a stale ``draft`` row must not list it as a draft).
    """
    n = 0
    for iss in open_issues:
        if str(iss.get("state", "open")).lower() != "open":
            continue
        names = _label_names(iss)
        if label in names and "UAT" in names and not (_NON_WORK_LABELS & names):
            n += 1
    return n


def resolve_sprint_state(
    label: str,
    project: str,
    *,
    open_issues: Optional[list[dict]] = None,
    live: Optional[list[dict]] = None,
    lifecycle: Optional[str] = None,
    merged_branches: Optional[Iterable[str]] = None,
    signed_off: bool = False,
    row: Optional[dict] = None,
    now: Optional[datetime] = None,
) -> dict:
    """Return ``{label, running, on_board, state, open_ticket_count, ...}``.

    #2853: with 0 open tickets and not running, the sprint is ``completed`` when
    its ``sprint/<label>`` branch is in ``merged_branches`` or it was
    ``signed_off``; and ``hidden`` (with ``purge`` = True) when it never ran and
    its DB ``row`` is older than 24 h. ``completed`` results carry
    ``write_completed`` = True when the DB lifecycle is not yet completed.

    ``state`` is one of running, draft, ready, needs_signoff, completed, hidden.
    ``on_board`` = open mirrored tickets carrying ``label`` > 0, OR running.

    ``open_issues`` / ``live`` / ``lifecycle`` let a caller resolving many
    labels pass pre-read data so the mirror and runtime dir are read once;
    omitted, each is read here. Never calls ``gh`` or ``git``.
    """
    import db  # noqa: PLC0415

    if live is None:
        live = running_sprints(project)
    if open_issues is None:
        try:
            open_issues = db.get_mirrored_issues(project, state="open")
        except Exception:
            open_issues = []
    if lifecycle is None:
        try:
            row = db.get_sprint(label, project=project)
            lifecycle = db.canonical_lifecycle(row["state"] if row else None)
        except Exception:
            lifecycle = "unknown"
    else:
        lifecycle = db.canonical_lifecycle(lifecycle)

    live_hit = any(r.get("sprint_label") == label and _same_repo(r.get("project", ""), project)
                   for r in live)
    running = live_hit or lifecycle == "running"
    count = _open_ticket_count(label, open_issues)
    on_board = count > 0 or running

    if running:
        state = "running"
    elif lifecycle in _LIFECYCLE_TO_STATE:
        state = _LIFECYCLE_TO_STATE[lifecycle]
    else:
        state = "draft" if on_board else "hidden"
    if state == "draft" and not on_board:
        state = "hidden"

    write_completed = purge = False
    if not running and count == 0:
        shipped = signed_off or f"sprint/{label}" in set(merged_branches or ())
        if shipped and state != "completed" and lifecycle != "deleted":
            state = "completed"
            write_completed = True
        elif state not in ("completed",) and not shipped and _never_ran(row, lifecycle):
            created = _parse_ts((row or {}).get("created_at"))
            if created and (now or datetime.now(timezone.utc)) - created > HIDE_AFTER:
                state, purge = "hidden", True
    return {"label": label, "running": running, "on_board": on_board,
            "state": state, "open_ticket_count": count,
            "write_completed": write_completed, "purge": purge}


def _never_ran(row: Optional[dict], lifecycle: str) -> bool:
    """A DB row exists, is still draft-like, and no run was ever ingested."""
    if not row or lifecycle not in ("draft", "unknown"):
        return False
    return not (row.get("run_ingested_at") or row.get("started_at"))


def _parse_ts(raw) -> Optional[datetime]:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def apply_sprint_state(res: dict, project: str) -> None:
    """Persist what :func:`resolve_sprint_state` decided. Local DB only — never GitHub.

    ``completed`` writes lifecycle completed once (idempotent); a purged
    never-ran sprint has its DB row deleted.
    """
    import db  # noqa: PLC0415

    try:
        if res.get("write_completed"):
            db.mark_sprint_completed(res["label"], project)
        elif res.get("purge"):
            db.delete_sprint_row(res["label"], project)
    except Exception:
        pass
