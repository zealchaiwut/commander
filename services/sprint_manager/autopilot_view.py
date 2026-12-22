"""Read-side views for the autopilot API (#3014): estimates, previews, summaries, report."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

from services.sprint_manager import autopilot_runner as ar
from services.sprint_manager.sizing import minutes_from_letter

DEFAULT_TICKET_MINUTES = 15  # unsized ticket: treat as M
PAUSED_BY_OPERATOR = "paused_by_operator"


def sprint_minutes(issues: list[dict]) -> int:
    """Estimated wall-clock minutes for a sprint from its tickets' size-X labels."""
    total = 0
    for i in issues:
        names = {(l.get("name") if isinstance(l, dict) else l) for l in i.get("labels", [])}
        mins = next((minutes_from_letter(n[5:]) for n in sorted(names)
                     if n and n.startswith("size-") and minutes_from_letter(n[5:])), 0)
        total += mins or DEFAULT_TICKET_MINUTES
    return total


def estimate_lanes(queues: list[dict], minutes_for: Callable[[str, str], int],
                   now: Optional[datetime] = None) -> dict:
    """``{"est_end": iso, "est_lanes": {project: [{sprint, start, end}]}}``.

    Sprints within a project run back to back; projects run in parallel.
    """
    now = now or datetime.now(timezone.utc)
    lanes: dict[str, list[dict]] = {}
    latest = now
    for q in queues:
        cursor = now
        lane = []
        for s in q["sprints"]:
            label = s["label"] if isinstance(s, dict) else s
            end = cursor + timedelta(minutes=minutes_for(q["project"], label))
            lane.append({"sprint": label, "start": cursor.isoformat(), "end": end.isoformat()})
            cursor = end
        lanes[q["project"]] = lane
        latest = max(latest, cursor)
    return {"est_end": latest.isoformat(), "est_lanes": lanes}


def preview_queues(
    projects: list[dict],
    *,
    resolve_sprints: Callable[[str], list[str]],
    readiness: Callable[[str, str], dict],
    active_sprint: Callable[[str], Optional[str]],
) -> list[dict]:
    """Per-sprint readiness without side effects.

    ``readiness(project, sprint)`` -> ``{"ready": bool, "reason": str, "excluded": bool}``.
    """
    queues = []
    for p in projects:
        project = p["project"]
        wanted = p.get("sprints")
        labels = resolve_sprints(project) if wanted in (None, "all_ready") else list(wanted)
        running = active_sprint(project)
        out = []
        for label in labels:
            if running and label == running:
                out.append({"label": label, "readiness": "running_joins_first",
                            "reason": "already running; it finishes first and the queue continues"})
                continue
            r = readiness(project, label) or {}
            if r.get("excluded"):
                out.append({"label": label, "readiness": "excluded", "reason": r.get("reason", "")})
            elif r.get("ready"):
                out.append({"label": label, "readiness": "ready", "reason": ""})
            elif wanted == "all_ready":
                out.append({"label": label, "readiness": "excluded",
                            "reason": r.get("reason") or "not ready"})
            else:
                out.append({"label": label, "readiness": "fix_first",
                            "reason": r.get("reason") or "not ready"})
        if wanted == "all_ready":
            out = [o for o in out if o["readiness"] != "excluded"] + \
                  [o for o in out if o["readiness"] == "excluded"]
        queues.append({"project": project, "sprints": out})
    return queues


def current_step(rec: dict) -> Optional[dict]:
    for q in rec.get("queues", []):
        for s in q["sprints"]:
            if s["state"] not in ar.TERMINAL_SPRINT and s["state"] != "queued":
                return {"project": q["project"], "sprint": s["label"], "step": s["state"]}
    return None


def display_status(rec: dict, repo_root: Path) -> str:
    """running | paused | stopping | stopped | done (stop flag set while still running = stopping)."""
    status = rec.get("status", "running")
    aid = rec["autopilot_id"]
    if status == "running":
        if ar.stop_requested(aid, repo_root):
            return "stopping"
        if ar.pause_requested(aid, repo_root):
            return "paused"
    return status


def position(queue: dict) -> dict:
    sprints = queue["sprints"]
    done = sum(1 for s in sprints if s["state"] in ar.TERMINAL_SPRINT)
    return {"done": done, "total": len(sprints),
            "x": min(done + 1, len(sprints)) if sprints else 0, "y": len(sprints)}


def run_view(rec: dict, repo_root: Path) -> dict:
    actions = rec.get("actions") or []
    parked = [{"project": q["project"], "sprint": s["label"], "tickets": s.get("failed") or [],
               "state": s["state"]}
              for q in rec["queues"] for s in q["sprints"]
              if s["state"] == "parked" or s.get("failed")]
    return {**rec, "status": display_status(rec, repo_root),
            "current_step": current_step(rec), "repairs_count": len(actions),
            "parked": parked,
            "queues": [{**q, "position": position(q)} for q in rec["queues"]]}


def list_runs(repo_root: Path) -> list[dict]:
    d = ar.runtime_dir(repo_root)
    out = []
    for p in d.glob("autopilot-*.json") if d.is_dir() else []:
        rec = ar.load_run(p.stem[len("autopilot-"):], repo_root)
        if rec:
            out.append(rec)
    return sorted(out, key=lambda r: r.get("started_at") or "")


def is_active(rec: dict) -> bool:
    return rec.get("status") in ("running", ar.PAUSED)


def active_run(repo_root: Path) -> Optional[dict]:
    act = [r for r in list_runs(repo_root) if is_active(r)]
    return act[-1] if act else None


def latest_run(repo_root: Path) -> Optional[dict]:
    return active_run(repo_root) or next(iter(reversed(list_runs(repo_root))), None)


def project_summary(repo_root: Path) -> dict[str, dict]:
    """Active autopilot per project: ``{repo: {autopilot_id, position, stop_at, state}}``."""
    rec = active_run(repo_root)
    if not rec:
        return {}
    return {q["project"]: {"autopilot_id": rec["autopilot_id"], "state": q["state"],
                           "position": position(q), "stop_at": rec.get("stop_at")}
            for q in rec["queues"]}


def render_report(rec: dict, repo_root: Path) -> str:
    v = run_view(rec, repo_root)
    lines = [f"## Autopilot Report {rec['autopilot_id']}", "",
             f"- Status: {v['status']}", f"- Started: {rec.get('started_at')}",
             f"- Finished: {rec.get('finished_at') or 'in progress'}",
             f"- Repairs: {v['repairs_count']}", ""]
    for q in v["queues"]:
        lines.append(f"## {q['project']} ({q['state']}"
                     + (f", {q['stop_reason']}" if q.get("stop_reason") else "") + ")")
        lines.append("")
        lines.append("| Sprint | State | Detail |")
        lines.append("|---|---|---|")
        for s in q["sprints"]:
            lines.append(f"| {s['label']} | {s['state']} | {s.get('detail') or ''} |")
        lines.append("")
    if v["parked"]:
        lines += ["## Parked Tickets", ""]
        lines += [f"- {p['project']} {p['sprint']}: {p['tickets']}" for p in v["parked"]]
        lines.append("")
    return "\n".join(lines)
