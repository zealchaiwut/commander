"""Autopilot runner: per-project sprint queues run back to back (#3012).

One *autopilot run* holds one *queue* per project. Queues of different
projects run in parallel (one thread each) and share the ICA slot cap
(:mod:`llm_slots`). Inside a queue, sprints run one at a time through the
states::

    queued -> readiness -> running -> wrap_up -> merging -> done
                                                  | parked | failed | skipped

State is persisted to ``.commander/runtime/autopilot-<id>.json`` after every
transition, so :func:`resume_interrupted` can pick a run up after a restart.
Nothing here starts on its own and there is no schedule field: a run exists
only because :func:`start_autopilot` was called.

All I/O with the outside world goes through :class:`AutopilotOps`, so the state
machine is testable without GitHub, agents or a server.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from services.sprint_manager.dispatch_runner import runtime_dir

SPRINT_STATES = (
    "queued", "readiness", "running", "wrap_up", "merging",
    "done", "parked", "failed", "skipped", "stopped",
)
TERMINAL_SPRINT = frozenset({"done", "parked", "failed", "skipped", "stopped"})
WAITING_SLOT = "waiting_slot"

STOP_NOT_READY = "not_ready"
STOP_FAILED = "sprint_failed"
STOP_REQUESTED = "stopped"
STOP_AT = "stop_at"
STOP_MAX_SPRINTS = "max_sprints"
STOP_NOTHING_MERGED = "nothing_merged"
STOP_MERGE_FAILED = "merge_failed"
STOP_USAGE = "usage_pause"
PAUSED = "paused"
STOP_WATCH_SECONDS = 2.0  # how often a running sprint re-checks Stop / stop_at


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class AutopilotOps:
    """Injected boundaries for one project. All return plain dicts/lists.

    active_run() -> {"run_id", "sprint_label"} | None   running dispatch now
    wait_run(run_id) -> {"ok": bool, "failed": [int]}   block until it ends
    readiness(sprint) -> {"ready": bool}
    preflight_fix(sprint) -> {"ok": bool}
    open_tickets(sprint) -> [int]
    dispatch(sprint, tickets) -> {"run_id", "ok": bool, "failed": [int]}
        overnight dispatch, continue-past-failure; blocks until it ends
    wrap_up(sprint, run_id) -> {"ok": bool}  the current run is done with its
        own sprint PR (#3048)
    merge(sprint, run_id) -> {"ok": bool}    merge that run's PR only
    wait_slot(on_wait, on_acquired) -> None   admission through the ICA cap
    merged_tickets(sprint) -> [int]      tickets merged into the sprint branch
        (#3013). When provided, a sprint with parked tickets still merges if at
        least one ticket merged; when absent the legacy rule applies (any
        failed ticket parks the sprint).
    usage_pct() -> float | None          highest usage % now (#3013)
    mark_pending_signoff(sprint) -> None record a merged sprint for the
        morning sign-off list. Autopilot never deploys UAT or signs off.
    """
    active_run: Callable[[], Optional[dict]]
    wait_run: Callable[[str], dict]
    readiness: Callable[[str], dict]
    preflight_fix: Callable[[str], dict]
    open_tickets: Callable[[str], list]
    dispatch: Callable[[str, list], dict]
    wrap_up: Callable[..., dict]
    merge: Callable[..., dict]
    wait_slot: Optional[Callable[[Callable[[], None], Callable[[], None]], None]] = None
    merged_tickets: Optional[Callable[[str], list]] = None
    usage_pct: Optional[Callable[[], Optional[float]]] = None
    mark_pending_signoff: Optional[Callable[[str], None]] = None
    stop_run: Optional[Callable[[str, bool], None]] = None
    # stop_run(run_id, kill) -> None  (#3043) stop the live dispatch run: write
    # its stop flag; ``kill`` also ends the running agent step at once.


def default_wait_slot(on_wait: Callable[[], None], on_acquired: Callable[[], None]) -> None:
    """Admission check through the shared ICA cap.

    Takes a slot and releases it at once: the agent spawns inside the dispatch
    hold their own slots, so holding one here would deadlock a small cap. This
    makes the queue wait (visibly) until capacity exists before it starts work.
    A no-op unless the provider is ICA.
    """
    from services.sprint_manager import llm_slots
    with llm_slots.gate("autopilot", on_wait=on_wait, on_acquired=on_acquired):
        pass


# ── persistence ──────────────────────────────────────────────────────────────

def autopilot_path(autopilot_id: str, repo_root: Path) -> Path:
    return runtime_dir(repo_root) / f"autopilot-{autopilot_id}.json"


def stop_flag_path(autopilot_id: str, repo_root: Path) -> Path:
    return runtime_dir(repo_root) / f"autopilot-{autopilot_id}.stop"


_ID_RE = re.compile(r"[A-Za-z0-9_-]+")
_save_lock = threading.Lock()


def save_run(rec: dict, repo_root: Path) -> None:
    rec["updated_at"] = _now()
    path = autopilot_path(rec["autopilot_id"], repo_root)
    with _save_lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(rec, indent=2, default=str), encoding="utf-8")
        tmp.replace(path)


def load_run(autopilot_id: str, repo_root: Path) -> Optional[dict]:
    if not _ID_RE.fullmatch(autopilot_id or ""):
        return None
    p = autopilot_path(autopilot_id, repo_root)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def request_stop(autopilot_id: str, repo_root: Path) -> bool:
    if load_run(autopilot_id, repo_root) is None:
        return False
    p = stop_flag_path(autopilot_id, repo_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(_now(), encoding="utf-8")
    return True


def stop_requested(autopilot_id: str, repo_root: Path) -> bool:
    return stop_flag_path(autopilot_id, repo_root).exists()


def pause_flag_path(autopilot_id: str, repo_root: Path) -> Path:
    return runtime_dir(repo_root) / f"autopilot-{autopilot_id}.pause"


def request_pause(autopilot_id: str, repo_root: Path) -> bool:
    if load_run(autopilot_id, repo_root) is None:
        return False
    p = pause_flag_path(autopilot_id, repo_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(_now(), encoding="utf-8")
    return True


def clear_pause(autopilot_id: str, repo_root: Path) -> None:
    pause_flag_path(autopilot_id, repo_root).unlink(missing_ok=True)


def pause_requested(autopilot_id: str, repo_root: Path) -> bool:
    return pause_flag_path(autopilot_id, repo_root).exists()


# ── events (#3014) ───────────────────────────────────────────────────────────

EVENT_TYPES = (
    "autopilot_started", "queue_advanced", "sprint_merged", "ticket_parked",
    "repair_applied", "queue_stopped", "autopilot_finished",
)
PAUSE_POLL_SECONDS = 2.0


def _default_sink(type: str, project: str, run_id: str, payload: dict) -> None:
    import db  # noqa: PLC0415 — dashboard module, only importable in-server
    db.record_dispatch_event(type, project=project, run_id=run_id, payload=payload)


event_sink: Callable[[str, str, str, dict], None] = _default_sink


def emit_event(rec: dict, type: str, project: str = "", **payload) -> None:
    """Append to the run's own event list and forward to the sink; never raises."""
    ev = {"type": type, "project": project, "at": _now(), **payload}
    rec.setdefault("events", []).append(ev)
    try:
        event_sink(type, project, rec["autopilot_id"], payload)
    except Exception:  # noqa: BLE001 — telemetry must not break a run
        pass


def _persist_repair(rec, project, sprint, level, action, entry, extra) -> None:
    """Mirror the action into the repair_actions table; never breaks a run."""
    try:
        from .repair import audit  # noqa: PLC0415
        kind = extra.get("kind")
        if kind not in audit.KINDS:
            kind = "retry" if action in ("preflight_fix",) else None
        if kind is None:
            return
        detail = {k: v for k, v in extra.items()
                  if k not in ("kind", "evidence_links", "commit_sha", "ticket")}
        detail.update(action=action, ok=entry["ok"])
        audit.record(rec["autopilot_id"], project, sprint, level, kind,
                     ticket=extra.get("ticket"), detail=detail,
                     evidence_links=extra.get("evidence_links"),
                     commit_sha=extra.get("commit_sha"))
    except Exception:  # noqa: BLE001
        pass


def log_repair(rec: dict, project: str, sprint: str, level: str, action: str,
               ok: bool, reversible: bool = False, **extra) -> dict:
    """Record one automatic repair in the run's action log (RP6)."""
    entry = {"id": len(rec.setdefault("actions", [])) + 1, "at": _now(),
             "project": project, "sprint": sprint, "level": level,
             "action": action, "ok": ok, "reversible": reversible, **extra}
    rec["actions"].append(entry)
    _persist_repair(rec, project, sprint, level, action, entry, extra)
    emit_event(rec, "repair_applied", project, sprint=sprint, level=level,
               action=action, ok=ok)
    return entry


# ── notifications (#3016) ────────────────────────────────────────────────────


def _default_notify(title: str, body: str, link: str) -> None:
    import notifier  # noqa: PLC0415 — dashboard module, only importable in-server
    notifier.NtfyNotifier().send(title, body, link)


notify_sink: Callable[[str, str, str], None] = _default_notify


def _run_link(rec: dict) -> str:
    try:
        import notifier  # noqa: PLC0415
        base = notifier._base_url()
    except Exception:  # noqa: BLE001
        base = (os.environ.get("COMMANDER_PUBLIC_URL") or "http://localhost:8000").rstrip("/")
    return f"{base}/autopilot/{rec['autopilot_id']}"


def notify(rec: dict, kind: str, title: str, body: str) -> None:
    """Send one ntfy if the policy allows ``kind``; never raises. No per-ticket kind."""
    flags = (rec.get("policy") or {}).get("notify") or {}
    if not flags.get(kind, True):
        return
    try:
        notify_sink(title, body, _run_link(rec))
    except Exception:  # noqa: BLE001 — a notification must not break a run
        pass


def new_run_record(
    projects: list[dict], policy: dict, stop_at_resolved: Optional[str] = None,
) -> dict:
    """``projects``: ``[{"project": "owner/repo", "sprints": ["sprint-1", ...]}]``."""
    return {
        "autopilot_id": uuid.uuid4().hex[:12],
        "status": "running",
        "policy": policy,
        "stop_at": stop_at_resolved,
        "started_at": _now(),
        "finished_at": None,
        "queues": [
            {
                "project": p["project"],
                "state": "queued",  # queued | running | waiting_slot | done | stopped
                "stop_reason": None,
                "sprints": [
                    {"label": s, "state": "queued", "run_id": None,
                     "attached": False, "tickets": [], "failed": [], "detail": ""}
                    for s in p["sprints"]
                ],
            }
            for p in projects
        ],
    }


# ── queue execution ──────────────────────────────────────────────────────────

class _QueueRunner:
    def __init__(self, rec: dict, queue: dict, ops: AutopilotOps, repo_root: Path,
                 stop_at: Optional[datetime], now_fn: Callable[[], datetime]):
        self.rec, self.q, self.ops = rec, queue, ops
        self.repo_root = repo_root
        self.stop_at = stop_at
        self.now_fn = now_fn
        policy = rec.get("policy") or {}
        self.max_sprints = int(policy.get("max_sprints_per_queue") or 10)
        self.usage_pause_pct = float(policy.get("usage_pause_pct") or 90)
        self._stopped_mid: Optional[str] = None

    def _save(self) -> None:
        save_run(self.rec, self.repo_root)

    def _set(self, sprint: dict, state: str, detail: str = "") -> None:
        sprint["state"] = state
        if detail:
            sprint["detail"] = detail
        self._save()

    def _boundary_stop(self) -> Optional[str]:
        if stop_requested(self.rec["autopilot_id"], self.repo_root):
            return STOP_REQUESTED
        if self.stop_at and self.now_fn() >= self.stop_at:
            return STOP_AT
        return None

    def _watch_stop(self, sprint: dict, fn: Callable[[], dict]) -> dict:
        """Run blocking ``fn`` while watching Stop / stop_at (#3043).

        On either, stop the live dispatch run (flag; plus killing the current
        step when the policy has ``finish_current_step`` false) so a sprint
        does not outlive the operator's Stop or the 07:00 cutoff.
        """
        if self.ops.stop_run is None:
            return fn()
        done = threading.Event()
        self._stopped_mid = None

        def watch() -> None:
            while not done.wait(STOP_WATCH_SECONDS):
                reason = self._boundary_stop()
                if not reason:
                    continue
                rid = sprint.get("run_id")
                if not rid:
                    try:
                        rid = (self.ops.active_run() or {}).get("run_id")
                    except Exception:  # noqa: BLE001
                        rid = None
                if not rid:
                    continue  # dispatch not registered yet; retry
                kill = not bool((self.rec.get("policy") or {}).get("finish_current_step", True))
                try:
                    self.ops.stop_run(rid, kill)
                    self._stopped_mid = reason
                except Exception:  # noqa: BLE001
                    continue
                return

        t = threading.Thread(target=watch, daemon=True)
        t.start()
        try:
            res = fn()
        finally:
            done.set()
            t.join()
        if self._stopped_mid:
            res = dict(res or {})
            res["stopped"] = self._stopped_mid
        return res

    def _usage_exceeded(self) -> bool:
        if self.ops.usage_pct is None:
            return False
        try:
            pct = self.ops.usage_pct()
        except Exception:  # noqa: BLE001 — unreadable usage must not stop a run
            return False
        return pct is not None and pct >= self.usage_pause_pct

    def _attach_existing(self) -> None:
        """A sprint already running for this project becomes sprint 1."""
        sprints = self.q["sprints"]
        if any(s["attached"] for s in sprints):
            return  # resumed run: already decided
        active = self.ops.active_run()
        if not active:
            return
        label = active.get("sprint_label")
        found = next((s for s in sprints if s["label"] == label), None)
        if found is None:
            found = {"label": label, "state": "queued", "run_id": None,
                     "attached": False, "tickets": [], "failed": [], "detail": ""}
        else:
            sprints.remove(found)
        found.update(attached=True, run_id=active.get("run_id"))
        sprints.insert(0, found)
        self._save()

    def run(self) -> None:
        q = self.q
        q["state"] = "running"
        self._save()
        try:
            self._attach_existing()
            self._loop()
        except Exception as exc:  # noqa: BLE001 — a crash must not kill other queues
            q["stop_reason"] = q["stop_reason"] or STOP_FAILED
            for s in q["sprints"]:
                if s["state"] not in TERMINAL_SPRINT:
                    s["state"] = "failed" if s["state"] != "queued" else "skipped"
                    s["detail"] = f"runner error: {exc}"
        if q["stop_reason"] == STOP_USAGE:
            q["state"] = PAUSED
        else:
            q["state"] = "done" if q["stop_reason"] is None else "stopped"
            if q["state"] == "stopped":
                emit_event(self.rec, "queue_stopped", q["project"], reason=q["stop_reason"])
                notify(self.rec, "stop", f"Queue stopped: {q['project']}",
                       f"Stopped: {q['stop_reason']}")
        self._save()

    def _loop(self) -> None:
        q = self.q
        started = 0
        for sprint in q["sprints"]:
            if sprint["state"] in TERMINAL_SPRINT:
                started += 1 if sprint["state"] != "skipped" else 0
                continue
            self._wait_while_paused()
            reason = q["stop_reason"] or self._boundary_stop()
            if reason is None and started >= self.max_sprints:
                reason = STOP_MAX_SPRINTS
            if reason is None and self._usage_exceeded():
                # Pause, not stop: remaining sprints stay queued so the run
                # can be resumed once usage allows.
                q["stop_reason"] = STOP_USAGE
                self._save()
                return
            if reason:
                q["stop_reason"] = q["stop_reason"] or reason
                self._set(sprint, "skipped", f"queue stopped: {q['stop_reason']}")
                continue
            started += 1
            emit_event(self.rec, "queue_advanced", q["project"], sprint=sprint["label"],
                       position=started, total=len(q["sprints"]))
            self._run_sprint(sprint)
            for t in sprint.get("failed") or []:
                emit_event(self.rec, "ticket_parked", q["project"],
                           sprint=sprint["label"], ticket=t)
            if sprint.get("failed"):  # one message per sprint, not per ticket
                ids = ", ".join(f"#{t}" for t in sprint["failed"])
                notify(self.rec, "parked", f"Ticket parked: {q['project']}",
                       f"{sprint['label']}: {ids}")
            if sprint.get("needs_human"):
                ids = ", ".join(f"#{t}" for t in sprint["needs_human"])
                notify(self.rec, "needs_human", f"Needs you: {q['project']}",
                       f"{sprint['label']}: {ids}")
            if sprint["state"] == "done":
                sprint["merged_at"] = _now()
                self._save()
                emit_event(self.rec, "sprint_merged", q["project"], sprint=sprint["label"],
                           merged=sprint.get("merged") or [])
            if sprint["state"] == "failed":
                q["stop_reason"] = sprint.get("stop_reason") or STOP_FAILED
            elif sprint["state"] == "parked" and sprint.get("detail") == "not ready":
                q["stop_reason"] = STOP_NOT_READY

    def _wait_while_paused(self) -> None:
        """Operator pause: hold at the sprint boundary until resume or stop."""
        aid = self.rec["autopilot_id"]
        if not pause_requested(aid, self.repo_root):
            return
        self.q["state"] = "paused_by_operator"
        self._save()
        while pause_requested(aid, self.repo_root) and not stop_requested(aid, self.repo_root):
            time.sleep(PAUSE_POLL_SECONDS)
        self.q["state"] = "running"
        self._save()

    def _wait_slot(self) -> None:
        waiter = self.ops.wait_slot or default_wait_slot

        def on_wait() -> None:
            self.q["state"] = WAITING_SLOT
            self._save()

        def on_acquired() -> None:
            self.q["state"] = "running"
            self._save()

        waiter(on_wait, on_acquired)
        if self.q["state"] == WAITING_SLOT:
            self.q["state"] = "running"
            self._save()

    def _ready(self, sprint: dict) -> bool:
        label = sprint["label"]
        if self.ops.readiness(label).get("ready"):
            return True
        res = self.ops.preflight_fix(label)  # once
        ready = bool(self.ops.readiness(label).get("ready"))
        log_repair(self.rec, self.q["project"], label, "L1", "preflight_fix",
                   ok=ready and bool((res or {}).get("ok", True)))
        self._save()
        return ready

    def _run_sprint(self, sprint: dict) -> None:
        label = sprint["label"]
        state = sprint["state"]
        # Resume entry points: later states re-enter where they left off.
        if state in ("queued", "readiness") and not sprint["attached"]:
            self._set(sprint, "readiness")
            if not self._ready(sprint):
                self._set(sprint, "parked", "not ready")
                return
        if state in ("queued", "readiness", "running"):
            self._set(sprint, "running")
            result = self._execute(sprint)
            if result.get("stopped"):
                # Stopped on purpose (Stop / stop_at), not a failure.
                reason = result["stopped"]
                q = self.q
                q["stop_reason"] = q["stop_reason"] or reason
                self._set(sprint, "stopped", f"stopped: {reason}")
                return
            sprint["failed"] = list(result.get("failed") or [])
            if result.get("needs_human"):
                sprint["needs_human"] = list(result["needs_human"])
            if self.ops.merged_tickets is not None:
                # Parked (failed/needs-human) tickets do not fail the sprint on
                # their own: success is judged on what actually merged.
                merged = list(self.ops.merged_tickets(label) or [])
                sprint["merged"] = merged
                if result.get("crashed"):
                    self._set(sprint, "failed", result.get("error") or "dispatch failed")
                    return
                if not merged:
                    sprint["stop_reason"] = STOP_NOTHING_MERGED
                    self._set(sprint, "failed", "nothing merged")
                    return
            elif not result.get("ok"):
                if result.get("crashed"):
                    self._set(sprint, "failed", result.get("error") or "dispatch failed")
                else:
                    self._set(sprint, "parked", "tickets failed")
                return
            state = "wrap_up"
        if state == "wrap_up":
            self._set(sprint, "wrap_up")
            if not sprint.get("run_id"):
                self._set(sprint, "failed", "no dispatch run recorded for this sprint")
                return
            wrap = _with_run_id(self.ops.wrap_up, label, sprint.get("run_id"))
            if not wrap.get("ok"):
                self._set(sprint, "failed", wrap.get("reason") or "wrap-up failed")
                return
            state = "merging"
        if state == "merging":
            self._set(sprint, "merging")
            if not _with_run_id(self.ops.merge, label, sprint.get("run_id")).get("ok"):
                sprint["stop_reason"] = STOP_MERGE_FAILED
                self._set(sprint, "failed", "merge failed")
                return
            if self.ops.mark_pending_signoff is not None:
                self.ops.mark_pending_signoff(label)
        self._set(sprint, "done")

    def _execute(self, sprint: dict) -> dict:
        """Attach to a live run for this sprint, else dispatch what is left."""
        label = sprint["label"]
        active = self.ops.active_run()
        if active and active.get("sprint_label") == label:
            sprint["run_id"] = active.get("run_id")
            sprint["attached"] = True
            self._save()
            return self._watch_stop(sprint, lambda: self.ops.wait_run(active["run_id"]))  # no new dispatch
        if sprint.get("run_id"):
            # Our own or an attached run, saved at creation (#3049): finished or
            # interrupted while we were down. Running/queued tickets of an
            # interrupted run come back in ``failed`` and are parked.
            res = self._watch_stop(sprint, lambda: self.ops.wait_run(sprint["run_id"]))
            if res.get("ok") or res.get("failed"):
                return res
        tickets = list(self.ops.open_tickets(label))
        if not tickets:
            return {"ok": True, "failed": []}
        self._wait_slot()
        sprint["tickets"] = tickets
        self._save()
        def on_created(run_id: str) -> None:
            sprint["run_id"] = run_id
            self._save()  # persisted before any ticket finishes (#3049)

        try:
            res = self._watch_stop(sprint, lambda: _dispatch_with_callback(self.ops.dispatch, label, tickets, on_created))
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "crashed": True, "error": str(exc), "failed": []}
        sprint["run_id"] = res.get("run_id")
        self._save()
        return res


def _dispatch_with_callback(fn: Callable, label: str, tickets: list, cb: Callable) -> dict:
    """Call dispatch with ``on_run_created`` when the op accepts it (#3049)."""
    import inspect
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return fn(label, tickets)
    if "on_run_created" in params or any(p.kind is p.VAR_KEYWORD for p in params.values()):
        return fn(label, tickets, on_run_created=cb)
    return fn(label, tickets)


def _with_run_id(fn: Callable, label: str, run_id: Optional[str]) -> dict:
    """Call a wrap_up/merge op with the current run id (#3048).

    Ops that predate the run_id parameter (single-argument callables) are
    still called with the label only.
    """
    import inspect
    try:
        params = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):
        return fn(label)
    if any(p.kind is p.VAR_POSITIONAL for p in params) or len(
            [p for p in params if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]) >= 2:
        return fn(label, run_id)
    return fn(label)


def _parse_stop_at(rec: dict) -> Optional[datetime]:
    raw = rec.get("stop_at")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def execute_autopilot(
    rec: dict,
    ops_for: Callable[[str], AutopilotOps],
    *,
    repo_root: Path,
    now_fn: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> dict:
    """Run every unfinished queue in parallel; return when all have ended."""
    if not rec.get("events"):
        emit_event(rec, "autopilot_started", queues=[q["project"] for q in rec["queues"]])
    save_run(rec, repo_root)
    stop_at = _parse_stop_at(rec)
    threads = []
    for q in rec["queues"]:
        if q["state"] in ("done", "stopped"):
            continue
        runner = _QueueRunner(rec, q, ops_for(q["project"]), repo_root, stop_at, now_fn)
        t = threading.Thread(target=runner.run, name=f"autopilot-{rec['autopilot_id']}-{q['project']}",
                             daemon=True)
        threads.append(t)
        t.start()
    for t in threads:
        t.join()
    stopped = stop_requested(rec["autopilot_id"], repo_root)
    paused = any(q["state"] == PAUSED for q in rec["queues"])
    rec["status"] = "stopped" if stopped else (PAUSED if paused else "done")
    rec["finished_at"] = None if rec["status"] == PAUSED else _now()
    if rec["status"] != PAUSED:
        emit_event(rec, "autopilot_finished", status=rec["status"])
        if not rec.get("report_notified"):
            rec["report_notified"] = True
            notify(rec, "morning_report", "Autopilot morning report",
                   "Your overnight autopilot run has finished.")
    save_run(rec, repo_root)
    return rec


def start_autopilot(
    rec: dict,
    ops_for: Callable[[str], AutopilotOps],
    *,
    repo_root: Path,
    background: bool = True,
    now_fn: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> dict:
    save_run(rec, repo_root)
    kwargs = dict(rec=rec, ops_for=ops_for, repo_root=repo_root, now_fn=now_fn)
    if not background:
        return execute_autopilot(**kwargs)
    threading.Thread(target=execute_autopilot, kwargs=kwargs,
                     name=f"autopilot-{rec['autopilot_id']}", daemon=True).start()
    return rec


def resume_paused(
    autopilot_id: str,
    ops_for: Callable[[str], AutopilotOps],
    *,
    repo_root: Path,
    background: bool = True,
) -> Optional[dict]:
    """Resume a run paused for usage; the paused queues pick up at the next
    queued sprint. Returns the record, or None if it is not paused."""
    rec = load_run(autopilot_id, repo_root)
    if rec is None or rec.get("status") != PAUSED or stop_requested(autopilot_id, repo_root):
        return None
    for q in rec["queues"]:
        if q["state"] == PAUSED:
            q["state"] = "running"
            q["stop_reason"] = None
    rec["status"] = "running"
    return start_autopilot(rec, ops_for, repo_root=repo_root, background=background)


def resume_interrupted(
    ops_for: Callable[[str], AutopilotOps],
    *,
    repo_root: Path,
    background: bool = True,
) -> list[str]:
    """Restart runs left ``running`` by a server stop; returns their ids.

    Each queue re-enters at its current sprint: a live dispatch is re-attached,
    otherwise only the still-open tickets are dispatched (never a duplicate).
    """
    resumed: list[str] = []
    d = runtime_dir(repo_root)
    if not d.is_dir():
        return resumed
    for p in sorted(d.glob("autopilot-*.json")):
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if rec.get("status") != "running" or stop_requested(rec["autopilot_id"], repo_root):
            continue
        for q in rec.get("queues", []):
            if q.get("state") == WAITING_SLOT:
                q["state"] = "running"
        start_autopilot(rec, ops_for, repo_root=repo_root, background=background)
        resumed.append(rec["autopilot_id"])
    return resumed
