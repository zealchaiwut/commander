"""One sprint view that every dashboard surface reads (#2991).

The sidebar pill, Overview row, Needs attention, Plan row, Run header / ticket
list and History each used to derive a sprint's tickets and status on their own,
so a sprint re-dispatched for two of eight tickets showed only those two on some
surfaces. :func:`build_sprint_view` is now the single derivation:

* **tickets** = open *and* closed issues carrying the sprint label, from the
  GitHub issues mirror;
* each ticket's **status** = its latest step result across *every* dispatch run
  of the sprint (not just the newest run);
* **sprint status** = live run first, then lifecycle, via
  :func:`sprint_state.resolve_sprint_state`.

Local sources only — no ``gh`` and no ``git`` call is ever made here.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional

from services.sprint_manager import sprint_state

_ALL_RUN_STATUSES = frozenset(
    {"queued", "running", "paused", "done", "failed", "stopped"})

# Ticket status values.
PENDING, RUNNING, CODED, DONE, FAILED, SKIPPED = (
    "pending", "running", "coded", "done", "failed", "skipped")


def _ticket_status(outcome: Optional[dict]) -> tuple[str, Optional[str]]:
    if not outcome:
        return PENDING, None
    step = outcome.get("step")
    if not outcome.get("ok"):
        return FAILED, step
    if step == "tester":
        return DONE, step
    return CODED, step


def latest_outcomes(runs: Iterable[dict]) -> dict[int, dict]:
    """Latest per-ticket ``coder``/``tester`` outcome across all ``runs``.

    Ordered by ``finished_at``; ties go to the later run / later outcome.
    """
    best: dict[int, tuple[str, dict]] = {}
    ordered = sorted(runs, key=lambda r: r.get("started_at") or "")
    for run in ordered:
        for o in run.get("outcomes") or []:
            if o.get("step") not in ("coder", "tester"):
                continue
            try:
                num = int(o.get("issue"))
            except (TypeError, ValueError):
                continue
            key = o.get("finished_at") or ""
            prev = best.get(num)
            if prev is None or key >= prev[0]:
                best[num] = (key, o)
    return {n: o for n, (_, o) in best.items()}


def sprint_runs(label: str, project: str, repo_root: Optional[Path] = None) -> list[dict]:
    """Every dispatch run (any status) of ``label`` — local run files only."""
    from services.sprint_manager.dispatch_runner import (  # noqa: PLC0415
        _COMMANDER_ROOT, list_dispatch_runs)
    return list_dispatch_runs(Path(repo_root) if repo_root else _COMMANDER_ROOT,
                              statuses=_ALL_RUN_STATUSES, sprint_label=label,
                              repo=project)


def sprint_tickets(label: str, issues: Iterable[dict]) -> list[dict]:
    """Open + closed work issues carrying ``label`` (number ascending)."""
    out = []
    for iss in issues:
        names = sprint_state._label_names(iss)
        if label in names and not (sprint_state._NON_WORK_LABELS & names):
            out.append(iss)
    return sorted(out, key=lambda i: i.get("number") or 0)


def build_sprint_view(
    label: str,
    project: str,
    *,
    issues: Optional[list[dict]] = None,
    live: Optional[list[dict]] = None,
    runs: Optional[list[dict]] = None,
    lifecycle: Optional[str] = None,
    row: Optional[dict] = None,
    repo_root: Optional[Path] = None,
    merged_branches: Optional[Iterable[str]] = None,
    signed_off: bool = False,
) -> dict:
    """Return ``{label, project, running, state, status, tickets, counts, ...}``.

    ``issues`` (all states), ``live`` and ``runs`` may be passed pre-read by a
    caller resolving many sprints; omitted, each is read from local sources.
    """
    import db  # noqa: PLC0415

    if issues is None:
        try:
            issues = db.get_mirrored_issues(project)
        except Exception:
            issues = []
    if live is None:
        live = sprint_state.running_sprints(project, repo_root)
    if runs is None:
        try:
            runs = sprint_runs(label, project, repo_root)
        except Exception:
            runs = []

    res = sprint_state.resolve_sprint_state(
        label, project,
        open_issues=[i for i in issues if str(i.get("state", "open")).lower() == "open"],
        live=live, lifecycle=lifecycle, merged_branches=merged_branches,
        signed_off=signed_off, row=row)

    outcomes = latest_outcomes(runs)
    in_flight: set[int] = set()
    skipped: set[int] = set()
    for run in runs:
        if run.get("status") in ("queued", "running"):
            for c in run.get("current_steps") or []:
                if c.get("issue") is not None:
                    in_flight.add(int(c["issue"]))
        skipped.update(int(n) for n in run.get("skipped") or [])

    tickets = []
    for iss in sprint_tickets(label, issues):
        num = iss.get("number")
        status, step = _ticket_status(outcomes.get(num))
        if num in in_flight:
            status = RUNNING
        elif status == PENDING and num in skipped:
            status = SKIPPED
        tickets.append({
            "number": num, "title": iss.get("title", ""),
            "state": str(iss.get("state", "open")).lower(),
            "status": status, "step": step,
            "labels": sorted(sprint_state._label_names(iss)),
        })

    counts: dict[str, int] = {}
    for t in tickets:
        counts[t["status"]] = counts.get(t["status"], 0) + 1
    return {
        "label": label, "project": project,
        "running": res["running"], "state": res["state"],
        "status": "running" if res["running"] else res["state"],
        "on_board": res["on_board"], "open_ticket_count": res["open_ticket_count"],
        "write_completed": res["write_completed"], "purge": res["purge"],
        "tickets": tickets, "counts": counts, "run_ids": [r.get("run_id") for r in runs],
    }
