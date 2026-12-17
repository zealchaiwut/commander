"""Overnight queue registry, report and API-facing helpers (#2706).

Wraps the #2705 engine (``overnight_queue``) with: queue ids, persisted queue
records, per-sprint status, stop handling and the markdown morning report.
Side effects the engine needs go through ``QueueOps`` so tests inject fakes.
"""
from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, time as dtime
from pathlib import Path
from typing import Any, Callable, Optional

from services.sprint_manager import overnight_queue as oq
from services.sprint_manager.dispatch_runner import runtime_dir

STOP_AFTER_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
ALL_READY = "all_ready"
DEFAULT_MAX_CHILD_RETRIES = 2


def validate_stop_after(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str) or not STOP_AFTER_RE.match(value):
        raise ValueError("stop_after must be HH:MM (24h)")
    return value


def resolve_stop_after(value: Optional[str], now: Optional[datetime] = None) -> Optional[datetime]:
    """Next occurrence of local HH:MM at/after ``now`` (naive local datetime)."""
    if not value:
        return None
    now = now or datetime.now()
    hh, mm = (int(x) for x in value.split(":"))
    target = datetime.combine(now.date(), dtime(hh, mm))
    if target <= now:
        from datetime import timedelta
        target += timedelta(days=1)
    return target


def queue_path(queue_id: str, repo_root: Path) -> Path:
    return runtime_dir(repo_root) / f"overnight-queue-{queue_id}.json"


def _now() -> str:
    return datetime.now().astimezone().isoformat()


def save_queue(rec: dict, repo_root: Path) -> None:
    p = queue_path(rec["queue_id"], repo_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    tmp.replace(p)


def load_queue(queue_id: str, repo_root: Path) -> Optional[dict]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", queue_id or ""):
        return None
    p = queue_path(queue_id, repo_root)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def list_queues(repo_root: Path) -> list[dict]:
    d = runtime_dir(repo_root)
    out: list[dict] = []
    if d.is_dir():
        for f in d.glob("overnight-queue-*.json"):
            try:
                out.append(json.loads(f.read_text(encoding="utf-8")))
            except Exception:
                continue
    return sorted(out, key=lambda r: r.get("created_at", ""))


def sprint_statuses(rec: dict, engine: Optional[dict]) -> list[dict]:
    """Per-sprint status: pending | running | done | failed | stopped."""
    sprints = rec.get("sprints") or []
    idx = int((engine or {}).get("sprint_index", 0))
    qstate = rec.get("state")
    out = []
    for i, label in enumerate(sprints):
        if i < idx:
            st = "done"
        elif i == idx and qstate == "running":
            st = "running"
        elif i == idx and qstate == "stopped":
            st = "failed" if (engine or {}).get("stop_reason") == oq.STOP_STEP_FAILED else "stopped"
        elif i > idx and qstate == "stopped":
            st = "stopped"
        elif qstate == "done":
            st = "done"
        else:
            st = "pending"
        out.append({"sprint": label, "status": st})
    return out


def queue_view(rec: dict, repo_root: Path) -> dict:
    engine = oq.load_state(rec["project"], repo_root) if rec.get("engine_started") else None
    if engine is not None and engine.started_at != rec.get("engine_started_at"):
        engine = None  # state file belongs to another (older) queue run
    ed = engine.to_dict() if engine else None
    state = rec.get("state", "queued")
    if ed:
        if rec.get("stop_requested"):
            state = "stopped"
        elif ed.get("status") in ("running", "stopped", "done"):
            state = ed["status"]
    view_rec = dict(rec, state=state)
    sprints = sprint_statuses(view_rec, ed)
    completed = sum(1 for s in sprints if s["status"] == "done")
    return {
        "queue_id": rec["queue_id"],
        "project": rec["project"],
        "state": state,
        "stop_reason": (ed or {}).get("stop_reason") or ("stop_flag" if rec.get("stop_requested") else None),
        "stop_after": rec.get("stop_after"),
        "signoff": rec.get("signoff", False),
        "max_child_retries": rec.get("max_child_retries"),
        "created_at": rec.get("created_at"),
        "sprints": sprints,
        "completed": completed,
        "total": len(sprints),
        "engine": ed,
    }


def active_queue_summary(repo_root: Path) -> Optional[dict]:
    """Most recent running/queued queue as {id, completed, total}, else None."""
    for rec in reversed(list_queues(repo_root)):
        v = queue_view(rec, repo_root)
        if v["state"] in ("queued", "running"):
            return {"id": v["queue_id"], "completed": v["completed"], "total": v["total"]}
    return None


def create_queue(
    *,
    project: str,
    sprints: list[str],
    signoff: bool,
    stop_after: Optional[str],
    max_child_retries: int,
    repo_root: Path,
    ops: Optional[oq.QueueOps] = None,
    provider: str = "",
    background: bool = True,
    usage_summary_fn: Callable[[], Optional[dict]] = lambda: None,
    sprint_tickets_fn: Callable[[str], list[int]] = lambda s: [],
    wait_fn: Optional[Callable[[], bool]] = None,
    wait_poll_s: float = 15.0,
) -> dict:
    """Create (and, with ``ops``, start) a queue record.

    ``wait_fn`` (#2938): when given, the engine thread holds the queue in
    ``queued`` until ``wait_fn()`` returns True (e.g. the project's running
    sprint finished), unless a stop is requested meanwhile.
    """
    qid = uuid.uuid4().hex[:12]
    rec = {
        "queue_id": qid, "project": project, "sprints": list(sprints),
        "signoff": bool(signoff), "stop_after": stop_after,
        "max_child_retries": int(max_child_retries), "state": "queued",
        "stop_requested": False, "created_at": _now(), "engine_started": False,
    }
    save_queue(rec, repo_root)
    if ops is None:
        return rec

    config = oq.QueueConfig(
        project=project, sprints=list(sprints), provider=provider,
        stop_after=resolve_stop_after(stop_after), uat_signoff_enabled=bool(signoff),
        max_child_sprints=int(max_child_retries), repo_root=repo_root,
    )

    def _go() -> None:
        try:
            if wait_fn is not None:
                import time as _time
                while not wait_fn():
                    cur = load_queue(qid, repo_root) or rec
                    if cur.get("stop_requested"):
                        return
                    _time.sleep(wait_poll_s)
                rec.update({k: v for k, v in (load_queue(qid, repo_root) or {}).items()
                            if k == "stop_requested"})
                if rec.get("stop_requested"):
                    return
            engine = oq.OvernightQueue(config, ops, usage_summary_fn=usage_summary_fn,
                                       sprint_tickets_fn=sprint_tickets_fn)
            rec["engine_started"] = True
            rec["engine_started_at"] = engine.state.started_at
            rec["state"] = "running"
            save_queue(rec, repo_root)
            engine.run()
        except oq.QueueRejected as exc:
            rec["state"], rec["error"] = "stopped", str(exc)
            save_queue(rec, repo_root)
        except Exception as exc:  # noqa: BLE001 — never lose the failure
            rec["state"], rec["error"] = "stopped", f"{type(exc).__name__}: {exc}"
            save_queue(rec, repo_root)

    if background:
        threading.Thread(target=_go, name=f"overnight-queue-{qid}", daemon=True).start()
    else:
        _go()
    return load_queue(qid, repo_root) or rec


def stop_queue(queue_id: str, repo_root: Path) -> Optional[dict]:
    """Halt the queue so no new sprint starts. Idempotent. None if unknown."""
    rec = load_queue(queue_id, repo_root)
    if rec is None:
        return None
    if queue_view(rec, repo_root)["state"] != "done":
        rec["stop_requested"] = True
        rec["state"] = "stopped"
        save_queue(rec, repo_root)
        oq.request_stop(rec["project"], repo_root)
    return queue_view(rec, repo_root)


# ── report ───────────────────────────────────────────────────────────────────

def _none_or(lines: list[str]) -> list[str]:
    return lines or ["- none"]


def render_report(
    view: dict,
    *,
    merged_prs: Optional[list[dict]] = None,
    spec_edits: Optional[list[dict]] = None,
    usage: Optional[dict] = None,
) -> str:
    eng = view.get("engine") or {}
    out = [f"# Overnight queue {view['queue_id']}", "",
           f"- Project: {view['project']}", f"- State: {view['state']}"]
    if view.get("stop_reason"):
        out.append(f"- Stop reason: {view['stop_reason']}")
    out += [f"- Progress: {view['completed']}/{view['total']} sprints", ""]

    out += ["## Sprint Results", ""]
    out += _none_or([f"- {s['sprint']}: {s['status']}" for s in view["sprints"]])

    out += ["", "## Merged PRs", ""]
    out += _none_or([f"- #{p.get('number')} {p.get('title', '')}".rstrip() + (f" ({p['url']})" if p.get("url") else "")
                     for p in (merged_prs or [])])

    out += ["", "## Child Sprints", ""]
    out += _none_or([f"- {c}" for c in eng.get("child_sprints") or view.get("child_sprints") or []])

    out += ["", "## Needs-Human Tickets", ""]
    out += _none_or([f"- #{t}" for t in eng.get("needs_human") or []])

    out += ["", "## Spec Edits", ""]
    out += _none_or([f"- #{e.get('issue')}: {e.get('summary', '')}".rstrip() for e in (spec_edits or [])])

    out += ["", "## Usage", ""]
    u = usage or {}
    secs = u.get("duration_s")
    if secs is None and eng.get("started_at") and eng.get("updated_at"):
        try:
            secs = (datetime.fromisoformat(eng["updated_at"]) - datetime.fromisoformat(eng["started_at"])).total_seconds()
        except ValueError:
            secs = None
    if secs is None and not u.get("input_tokens") and not u.get("output_tokens"):
        out.append("- none")
    else:
        out.append(f"- Time: {int(secs or 0)}s")
        out.append(f"- Tokens: {int(u.get('input_tokens') or 0)} in / {int(u.get('output_tokens') or 0)} out")
    return "\n".join(out) + "\n"
