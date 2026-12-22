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


def last_merge(queue: dict) -> Optional[dict]:
    """Most recent merged sprint in a queue: ``{sprint, at}`` or None."""
    done = [s for s in queue["sprints"] if s["state"] == "done"]
    if not done:
        return None
    s = max(done, key=lambda x: x.get("merged_at") or "")
    return {"sprint": s["label"], "at": s.get("merged_at")}


def project_summary(repo_root: Path) -> dict[str, dict]:
    """Active autopilot per project.

    ``{repo: {autopilot_id, position, stop_at, state, status, sprint, last_merge, repairs}}``.
    """
    rec = active_run(repo_root)
    if not rec:
        return {}
    status = display_status(rec, repo_root)
    n_repairs = len(rec.get("actions") or [])
    out = {}
    for q in rec["queues"]:
        cur = next((s["label"] for s in q["sprints"]
                    if s["state"] not in ar.TERMINAL_SPRINT and s["state"] != "queued"), None)
        out[q["project"]] = {
            "autopilot_id": rec["autopilot_id"], "state": q["state"], "status": status,
            "position": position(q), "stop_at": rec.get("stop_at"), "sprint": cur,
            "last_merge": last_merge(q), "repairs": n_repairs}
    return out


def global_summary(repo_root: Path) -> dict:
    """Run-level summary for the sidebar entry: ``{active, ever_run, autopilot_id, status, stop_at}``."""
    runs = list_runs(repo_root)
    rec = active_run(repo_root)
    if not rec:
        return {"active": False, "ever_run": bool(runs),
                "autopilot_id": runs[-1]["autopilot_id"] if runs else None,
                "status": runs[-1].get("status") if runs else None, "stop_at": None}
    fig = report_figures(rec)
    return {"active": True, "ever_run": True, "autopilot_id": rec["autopilot_id"],
            "status": display_status(rec, repo_root), "stop_at": rec.get("stop_at"),
            "est_end": rec.get("est_end") or rec.get("stop_at"),
            "project_count": len(rec["queues"]),
            "projects": [{"project": q["project"], **{k: position(q)[k] for k in ("done", "total")}}
                         for q in rec["queues"]],
            "current": current_step(rec), "repairs": fig["repairs"], "parked": fig["parked"]}


def parked_tickets(repo_root: Path) -> list[dict]:
    """Tickets the latest autopilot run parked: ``[{repo, ticket, sprint, autopilot_id, detail}]``."""
    rec = latest_run(repo_root)
    if not rec:
        return []
    return [{"repo": q["project"], "ticket": int(t), "sprint": s["label"],
             "autopilot_id": rec["autopilot_id"], "detail": s.get("detail") or ""}
            for q in rec["queues"] for s in q["sprints"] for t in (s.get("failed") or [])]


STOP_TEXT = {
    "stopped": "stopped by you", "stop_at": "stop time", "usage_pause": "usage 90%",
}


def _stop_text(rec: dict) -> str:
    stopped = [q for q in rec["queues"] if q.get("stop_reason")]
    if rec.get("status") == "stopped":
        return STOP_TEXT["stopped"]
    for q in stopped:
        r = q["stop_reason"]
        if r in ("stop_at", "usage_pause"):
            pct = int((rec.get("policy") or {}).get("usage_pause_pct") or 90)
            return "stop time" if r == "stop_at" else f"usage {pct}%"
    if stopped:
        return f"queue stopped: {stopped[0]['stop_reason']}"
    return "every queue empty"


def _duration(rec: dict) -> str:
    try:
        a = datetime.fromisoformat(rec["started_at"])
        b = datetime.fromisoformat(rec["finished_at"]) if rec.get("finished_at") \
            else datetime.now(timezone.utc)
    except (KeyError, TypeError, ValueError):
        return "unknown"
    mins = max(0, int((b - a).total_seconds() // 60))
    return f"{mins // 60}h {mins % 60}m"


def report_figures(rec: dict) -> dict:
    sprints = [s for q in rec["queues"] for s in q["sprints"]]
    merged_s = [s for s in sprints if s["state"] == "done" and s.get("merged") is not None
                or s["state"] == "done" and not s.get("failed")]
    tickets_total = sum(len(s.get("tickets") or []) for s in sprints)
    tickets_merged = sum(len(s.get("merged") or []) for s in sprints)
    parked = [(q["project"], s) for q in rec["queues"] for s in q["sprints"]
              if s.get("failed") or s["state"] == "parked"]
    return {"sprints_merged": len(merged_s), "sprints_total": len(sprints),
            "tickets_merged": tickets_merged, "tickets_total": tickets_total,
            "parked": sum(len(s.get("failed") or []) or 1 for _, s in parked),
            "repairs": len(rec.get("actions") or []),
            "waiting_signoff": len(merged_s)}


def render_report(rec: dict, repo_root: Path) -> str:
    v = run_view(rec, repo_root)
    f = report_figures(rec)
    finished = rec.get("finished_at") or "in progress"
    usage = rec.get("usage") or {}
    usage_txt = ", ".join(f"{k} {val}" for k, val in usage.items()) or "usage not recorded"
    lines = [
        "## Autopilot Report", "",
        f"**Finished {finished}** · {_stop_text(rec)}", "",
        f"{f['sprints_merged']} of {f['sprints_total']} sprints merged into develop. "
        f"{f['tickets_merged']} of {f['tickets_total']} tickets merged, "
        f"{f['parked']} parked, {f['waiting_signoff']} waiting for your UAT sign-off.", "",
        "| Sprints merged | Tickets merged | Parked | Repairs | Duration and usage |",
        "|---|---|---|---|---|",
        f"| {f['sprints_merged']}/{f['sprints_total']} | {f['tickets_merged']}/{f['tickets_total']} "
        f"| {f['parked']} | {f['repairs']} | {_duration(rec)} · {usage_txt} |", ""]
    actions = rec.get("actions") or []
    for q in v["queues"]:
        proj = q["project"]
        lines += [f"## {proj}", ""]
        lines += ["| Sprint | Result | Detail |", "|---|---|---|"]
        for s in q["sprints"]:
            lines.append(f"| {s['label']} | {s['state']} | {s.get('detail') or ''} |")
        lines.append("")
        prs = [(s["label"], s["pr"]) for s in q["sprints"] if s["state"] == "done" and s.get("pr")]
        if prs:
            lines += ["### PRs Merged Into Develop", ""]
            lines += [f"- {lbl}: {pr}" for lbl, pr in prs]
            lines.append("")
        parked = [s for s in q["sprints"] if s.get("failed")]
        if parked:
            lines += ["### Parked Tickets", ""]
            for s in parked:
                reason = s.get("detail") or s.get("stop_reason") or "failed"
                lines += [f"- #{t} ({s['label']}): {reason}" for t in s["failed"]]
            lines.append("")
        mine = [a for a in actions if a.get("project") == proj]
        if mine:
            by_type: dict[str, list[dict]] = {}
            for a in mine:
                by_type.setdefault(a.get("action", "repair"), []).append(a)
            lines += ["### Repairs", ""]
            for kind, items in by_type.items():
                link = f"/api/autopilot/{rec['autopilot_id']}/actions"
                lines.append(f"- [{kind}]({link}) × {len(items)}")
            lines.append("")
            quar = [a for a in mine if a.get("action") == "quarantine_test"]
            if quar:
                lines += ["### Quarantined Tests", ""]
                lines += [f"- {a.get('test') or a.get('sprint')}"
                          + (f" — [proof]({a['proof']})" if a.get("proof") else "") for a in quar]
                lines.append("")
        waiting = [s for s in q["sprints"] if s["state"] == "done"]
        if waiting:
            lines += ["### Waiting For UAT Sign-Off", ""]
            lines += [f"- {s['label']} ({len(s.get('merged') or [])}/{len(s.get('tickets') or [])})"
                      for s in waiting]
            lines.append("")
    return "\n".join(lines)
