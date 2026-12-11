"""Overnight sprint queue engine (#2705).

Runs a project's ordered sprints back-to-back so unattended runs do not stall
waiting for a human. Per sprint the steps are:

    preflight_fix -> babysitter -> retry -> complete -> (advance)

Every side effect goes through an injected boundary (``QueueOps``) so the
engine itself is pure orchestration + persistence and is testable with fakes.
It does not change how the babysitter, preflight-fix or ``uat_signoff`` work.

State is persisted after every step so a restarted server resumes from the
last persisted step without repeating completed ones.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from services.sprint_manager.dispatch_runner import runtime_dir

STEPS = ("preflight_fix", "babysitter", "retry", "complete")

MAX_CHILD_SPRINTS = 2
MAX_ATTEMPTS = 3
MAX_CONSECUTIVE_EMPTY = 2
DEFAULT_PAUSE_PCT = 90.0
NEEDS_HUMAN_LABEL = "needs-human"

STOP_STOP_AFTER = "stop_after"
STOP_NO_PROGRESS = "no progress"
STOP_USAGE = "usage"
STOP_FLAG = "stop_flag"
STOP_STEP_FAILED = "step_failed"


class QueueRejected(Exception):
    """Raised when a queue cannot start (e.g. ICA exclusivity)."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class QueueOps:
    """Injected boundaries. All return plain dicts/bools; none touch HTTP here.

    preflight_fix(sprint) -> {"ok": bool}
    babysit(sprint, tickets=None) -> {"ok": bool, "tickets": [int], "failed": [int]}
        ``tickets`` are those dispatched this round (each costs one attempt).
    create_child(parent, tickets) -> child sprint label
    complete(sprint, uat_signoff) -> {"ok": bool, "merged": int}
    label_needs_human(ticket) -> None
    emit(event: dict) -> None
    """

    preflight_fix: Callable[[str], dict]
    babysit: Callable[..., dict]
    create_child: Callable[[str, list[int]], str]
    complete: Callable[[str, bool], dict]
    label_needs_human: Callable[[int], Any]
    emit: Callable[[dict], Any] = lambda event: None


@dataclass
class QueueConfig:
    project: str
    sprints: list[str]
    provider: str = ""
    stop_after: Optional[datetime] = None  # local time; naive == local
    pause_pct: float = DEFAULT_PAUSE_PCT
    uat_signoff_enabled: bool = False
    max_child_sprints: int = MAX_CHILD_SPRINTS  # child-sprint retries per sprint (#2706)
    repo_root: Path = field(default_factory=Path)


@dataclass
class QueueState:
    project: str
    sprints: list[str]
    status: str = "queued"  # queued | running | stopped | done
    sprint_index: int = 0
    step: str = STEPS[0]  # next step to run for the current sprint
    attempts: dict[str, int] = field(default_factory=dict)  # ticket -> attempts
    sprint_tickets: list[int] = field(default_factory=list)
    pending_failed: list[int] = field(default_factory=list)
    child_sprints: list[str] = field(default_factory=list)  # for current sprint
    merged_this_sprint: int = 0
    consecutive_empty: int = 0
    needs_human: list[int] = field(default_factory=list)
    stop_reason: Optional[str] = None
    started_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict:
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d: dict) -> "QueueState":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**known)


def _slug(project: str) -> str:
    return project.replace("/", "__")


def state_path(project: str, repo_root: Path) -> Path:
    return runtime_dir(repo_root) / f"queue-{_slug(project)}.json"


def stop_flag_path(project: str, repo_root: Path) -> Path:
    return runtime_dir(repo_root) / f"queue-{_slug(project)}.stop"


def ica_lock_path(repo_root: Path) -> Path:
    return runtime_dir(repo_root) / "queue-ica.lock"


def load_state(project: str, repo_root: Path) -> Optional[QueueState]:
    p = state_path(project, repo_root)
    if not p.exists():
        return None
    try:
        return QueueState.from_dict(json.loads(p.read_text(encoding="utf-8")))
    except Exception:
        return None


def request_stop(project: str, repo_root: Path) -> None:
    p = stop_flag_path(project, repo_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(_now(), encoding="utf-8")


def usage_pct(summary: Optional[dict]) -> Optional[float]:
    """Highest usage percentage found in a usage_summary, or None if absent."""
    if not summary:
        return None
    vals: list[float] = []

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("pct", "percent", "used_pct", "usage_pct") and isinstance(v, (int, float)):
                    vals.append(float(v))
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(summary)
    return max(vals) if vals else None


class OvernightQueue:
    def __init__(
        self,
        config: QueueConfig,
        ops: QueueOps,
        *,
        usage_summary_fn: Callable[[], Optional[dict]] = lambda: None,
        now_fn: Callable[[], datetime] = datetime.now,
        sprint_tickets_fn: Callable[[str], list[int]] = lambda sprint: [],
    ) -> None:
        self.config = config
        self.ops = ops
        self.usage_summary_fn = usage_summary_fn
        self.now_fn = now_fn
        self.sprint_tickets_fn = sprint_tickets_fn
        existing = load_state(config.project, config.repo_root)
        if existing and existing.status in ("running", "queued"):
            self.state = existing  # resume
        else:
            self.state = QueueState(
                project=config.project, sprints=list(config.sprints), started_at=_now()
            )

    # ---- persistence / events -------------------------------------------------
    def _save(self) -> None:
        self.state.updated_at = _now()
        p = state_path(self.config.project, self.config.repo_root)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state.to_dict(), indent=2), encoding="utf-8")
        tmp.replace(p)

    def _emit(self, status: str, step: Optional[str] = None) -> None:
        s = self.state
        sprint = s.sprints[s.sprint_index] if s.sprint_index < len(s.sprints) else None
        self.ops.emit(
            {
                "event": "queue_advanced",
                "project": s.project,
                "sprint": sprint,
                "step": step if step is not None else s.step,
                "status": status,
            }
        )

    # ---- ICA exclusivity ------------------------------------------------------
    def _acquire_ica(self) -> None:
        if self.config.provider != "ica":
            return
        lock = ica_lock_path(self.config.repo_root)
        if lock.exists():
            try:
                holder = json.loads(lock.read_text(encoding="utf-8")).get("project")
            except Exception:
                holder = None
            if holder and holder != self.config.project:
                other = load_state(holder, self.config.repo_root)
                if other is not None and other.status == "running":
                    raise QueueRejected(
                        f"provider=ica allows one queue at a time; '{holder}' is already running"
                    )
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text(json.dumps({"project": self.config.project, "at": _now()}), encoding="utf-8")

    def _release_ica(self) -> None:
        lock = ica_lock_path(self.config.repo_root)
        try:
            if lock.exists() and json.loads(lock.read_text()).get("project") == self.config.project:
                lock.unlink()
        except Exception:
            pass

    # ---- stop rules -----------------------------------------------------------
    def _check_stop(self, after_sprint: bool = False) -> Optional[str]:
        if stop_flag_path(self.config.project, self.config.repo_root).exists():
            return STOP_FLAG
        sa = self.config.stop_after
        if sa is not None:
            now = self.now_fn()
            if sa.tzinfo is None and now.tzinfo is not None:
                now = now.replace(tzinfo=None)
            if now >= sa:
                return STOP_STOP_AFTER
        if self.state.consecutive_empty >= MAX_CONSECUTIVE_EMPTY:
            return STOP_NO_PROGRESS
        pct = usage_pct(self.usage_summary_fn())
        if pct is not None and pct >= self.config.pause_pct:
            return STOP_USAGE
        return None

    def _stop(self, reason: str) -> QueueState:
        self.state.status = "stopped"
        self.state.stop_reason = reason
        self._save()
        self._emit("stopped")
        self._release_ica()
        return self.state

    # ---- run ------------------------------------------------------------------
    def run(self) -> QueueState:
        s = self.state
        if s.status == "done":
            return s
        self._acquire_ica()
        s.status = "running"
        s.stop_reason = None
        self._save()

        while s.sprint_index < len(s.sprints):
            reason = self._check_stop()
            if reason:
                return self._stop(reason)
            sprint = s.sprints[s.sprint_index]
            if s.step == STEPS[0] and not s.sprint_tickets and not s.child_sprints:
                self._emit("started", STEPS[0])

            while s.step in STEPS:
                reason = self._check_stop()
                if reason:
                    return self._stop(reason)
                try:
                    ok = self._run_step(sprint, s.step)
                except _StopRequested as e:
                    return self._stop(e.reason)
                if not ok:
                    return self._stop(STOP_STEP_FAILED)
            self._advance()

        s.status = "done"
        self._save()
        self._emit("done", "advance")
        self._release_ica()
        return s

    def _advance(self) -> None:
        s = self.state
        s.consecutive_empty = s.consecutive_empty + 1 if s.merged_this_sprint == 0 else 0
        self._emit("advanced", "advance")
        s.sprint_index += 1
        s.step = STEPS[0]
        s.sprint_tickets = []
        s.pending_failed = []
        s.child_sprints = []
        s.merged_this_sprint = 0
        self._save()

    def _next_step(self, step: str) -> None:
        idx = STEPS.index(step)
        self.state.step = STEPS[idx + 1] if idx + 1 < len(STEPS) else "advance"

    def _run_step(self, sprint: str, step: str) -> bool:
        s = self.state
        self._emit("running", step)
        if step == "preflight_fix":
            res = self.ops.preflight_fix(sprint)
            if not (res or {}).get("ok", False):
                return False
        elif step == "babysitter":
            res = self.ops.babysit(sprint) or {}
            s.sprint_tickets = [int(t) for t in res.get("tickets", [])]
            for t in s.sprint_tickets:
                s.attempts[str(t)] = s.attempts.get(str(t), 0) + 1
            s.pending_failed = [int(t) for t in res.get("failed", [])]
        elif step == "retry":
            self._retry(sprint)
        elif step == "complete":
            res = self.ops.complete(sprint, bool(self.config.uat_signoff_enabled)) or {}
            s.merged_this_sprint = int(res.get("merged", 0) or 0)
        self._next_step(step)
        self._save()
        self._emit("completed", step)
        return True

    def _retry(self, sprint: str) -> None:
        """Retry failed tickets in child sprints (<=2 children, <=3 attempts each)."""
        s = self.state
        while s.pending_failed:
            eligible: list[int] = []
            for t in s.pending_failed:
                if s.attempts.get(str(t), 0) >= MAX_ATTEMPTS:
                    if t not in s.needs_human:
                        s.needs_human.append(t)
                        self.ops.label_needs_human(t)
                else:
                    eligible.append(t)
            s.pending_failed = eligible
            if not eligible or len(s.child_sprints) >= self.config.max_child_sprints:
                # Out of retry budget: whatever is still failing needs a human.
                for t in eligible:
                    if t not in s.needs_human:
                        s.needs_human.append(t)
                        self.ops.label_needs_human(t)
                s.pending_failed = []
                break
            reason = self._check_stop()
            if reason:
                return self._defer_stop(reason)
            child = self.ops.create_child(sprint, list(eligible))
            s.child_sprints.append(child)
            self._save()
            res = self.ops.babysit(child, tickets=list(eligible)) or {}
            for t in eligible:
                s.attempts[str(t)] = s.attempts.get(str(t), 0) + 1
            s.pending_failed = [int(t) for t in res.get("failed", [])]
            self._save()
            self._emit("retried", "retry")

    def _defer_stop(self, reason: str) -> None:
        # Stop is honoured at the next checkpoint in run(); leave state resumable.
        raise _StopRequested(reason)


class _StopRequested(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason
