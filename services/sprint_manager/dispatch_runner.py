"""Sprint dispatch as a queue consumer (issue #2315).

Restored per the operator decision on #2314 (option 1). The privileged agent
spawn lives here, inside Commander, so triggering a run is an ordinary API call
rather than something the caller must elevate for.

**This is a queue consumer, not a scheduler.** It executes the tickets it is
handed, in the order it is handed them, and stops on the first failure. The
three prohibitions carried from #2311 apply verbatim:

  * never mints child sprint labels
  * never reorders tickets
  * never writes sprint lifecycle state

It also does not decide *what* to run. Ordering is the caller's, because the old
rerun's auto-ordering once queued a delete-the-tests ticket ahead of the
deletions it covered.

Stops are honoured at step boundaries only. A coder step that has pushed and
labelled SIT is a consistent state; interrupting mid-step could leave a ticket
half-labelled, which is exactly what the AC forbids.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shlex
import signal
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from services.sprint_manager import stall_detector as _stall

RUNTIME_DIRNAME = "runtime"
STEPS = ("coder", "tester")
# Once-per-sprint wrap-up after every ticket's tester step succeeds, before the
# sprint→develop PR opens (issue #2343). Not part of the per-ticket loop.
WRAPUP_STEPS = ("reviewer", "documentor")

DEFAULT_MODEL = os.environ.get("COMMANDER_DISPATCH_MODEL", "claude-sonnet-5-5")
DEFAULT_AGENT_TIMEOUT = int(os.environ.get("COMMANDER_DISPATCH_AGENT_TIMEOUT", "3600"))
DEFAULT_REVIEWER_MODEL = "claude-haiku-4-5"
DEFAULT_DOCUMENTOR_MODEL = "claude-sonnet-5-5"

# Appended to every agent prompt. With the gate pipeline deleted, the
# instructions given to an agent are most of the quality bar that remains, so
# they are part of the dispatch contract rather than something a caller
# remembers to include (see #2316 for the objective half).
AGENT_PREAMBLE = """
Constraints for this run:
1. TEST BASELINE: {baseline_note} Pre-existing failures are NOT your problem —
   do not try to fix them. Your bar is: add no NEW failures.
2. Tests must NOT make live HTTP calls. Use TestClient in-process.
3. Do not reorder, retitle, or re-scope the ticket. Implement its acceptance
   criteria as written; if they are wrong, say so in a comment instead.
4. Never create, edit or comment on real GitHub issues to test a feature. Use the dry-run sink or mocks. The only real issue writes allowed are the label/comment updates on the ticket you are working on, and follow-ups the reviewer opens.
   To exercise ticket-create or estimator flows by hand, start a scratch server
   with `scripts/serve_scratch.sh <port>` (sets COMMANDER_TICKET_SINK=dry-run);
   never point such checks at PRD :8000 or UAT :8001.
5. Never stop processes by name (no pkill, killall, or kill on a pid found by name): other sprints share this machine. Stop only a process you started, by its pid or background task id.
""".strip()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class StepOutcome:
    issue: int
    step: str
    ok: bool
    detail: str = ""
    finished_at: str = field(default_factory=_now)
    duration_s: Optional[float] = None  # wall time of the step (#2501)
    selected_tests: Optional[list] = None  # tests the tester selected (#2707)

    def to_dict(self) -> dict:
        return {
            "issue": self.issue,
            "step": self.step,
            "ok": self.ok,
            "detail": self.detail,
            "finished_at": self.finished_at,
            "duration_s": self.duration_s,
            "selected_tests": self.selected_tests,
        }


def _run_provider() -> Optional[str]:
    """Provider for a new run — same source as the usage rows (OV2, #3104)."""
    try:
        from services.sprint_manager import llm_slots  # noqa: PLC0415
        return "ica" if llm_slots.effective_provider() == "ica" else "subscription"
    except Exception:  # noqa: BLE001 — unknown rather than guessed
        return None


@dataclass
class DispatchRun:
    run_id: str
    sprint_label: str
    tickets: list[int]
    repo: Optional[str] = None
    status: str = "queued"  # queued | running | paused | done | failed | stopped
    current_issue: Optional[int] = None
    current_step: Optional[str] = None
    failed_issue: Optional[int] = None
    failed_step: Optional[str] = None  # set on wrap-up failure (#2343)
    outcomes: list[StepOutcome] = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""
    sprint_branch: Optional[str] = None  # sprint/sprint-N when branch model is active (#2329)
    sprint_pr_number: Optional[int] = None  # PR opened from sprint branch → develop
    sprint_pr_error: Optional[str] = None  # why the sprint PR was not opened
    error: Optional[str] = None  # runner-level crash message
    # Sub-status of the current step, e.g. "waiting for ICA slot" (#2486).
    step_status: Optional[str] = None
    # Parsed reviewer output line (#2490); None until the reviewer reports one.
    reviewer_findings: Optional[dict] = None
    # Who/what dispatched the run: "ui", "api", or "claude-code:<session>" (#2495).
    # None on legacy run files written before this field existed.
    started_by: Optional[str] = None
    # Tickets the operator skipped mid-run (#2500). Not failures.
    skipped: list[int] = field(default_factory=list)
    # When the current step began (#2501); drives the live step timer.
    step_started_at: Optional[str] = None
    # Why the run ended (#2696); written once the run is terminal.
    stop_reason: Optional[str] = None
    # Pipelined mode (#2510): coder on N+1 while the tester verifies N.
    pipeline: bool = False
    # Keep-going mode (#2912): a failed ticket does not end the run. Tickets that
    # failed, and tickets skipped because they depend on a failed one.
    stop_on_failure: bool = False
    failed_tickets: list[int] = field(default_factory=list)
    dependency_skipped: list[int] = field(default_factory=list)
    # In-flight steps of a pipelined run, oldest first: [{issue, step, started_at}].
    inflight: list = field(default_factory=list)
    # Sprint Executive Summary issue for this run (#2958).
    summary_issue_number: Optional[int] = None
    summary_issue_url: Optional[str] = None
    summary_issue_error: Optional[str] = None
    # Reviewer wrap-up outputs (#2959): follow-up ticket numbers and a soft-fail warning.
    reviewer_follow_ups: list[int] = field(default_factory=list)
    reviewer_warning: Optional[str] = None
    # Restart auto-resume (#3089): where the run executes, which interrupted run
    # this continues, when, and which run later continued this one.
    cwd: Optional[str] = None
    resumed_from: Optional[str] = None
    resumed_at: Optional[str] = None
    resumed_by: Optional[str] = None
    # Set by the startup sweep; cleared once resume was attempted or declined.
    restart_pending_resume: bool = False
    # Wrap-up failure owned by the sprint, never a ticket (#2994):
    # {"step": "full_suite", "message": "Full suite: N new failures", "log_path": str|None}.
    sprint_failure: Optional[dict] = None
    # Test ids behind a full_suite failure, for the Run page (#3083).
    sprint_failure_tests: Optional[list] = None
    # Provider the run started on, from llm_slots.effective_provider() (#3107):
    # "ica" | "subscription". None on runs recorded before this field existed.
    provider: Optional[str] = None

    def active_steps(self) -> list[dict]:
        """Every in-flight step: both agents when pipelined, else the one current step."""
        if self.inflight:
            return [{"issue": i["issue"], "step": i["step"]} for i in list(self.inflight)]
        if self.current_issue is not None and self.current_step:
            return [{"issue": self.current_issue, "step": self.current_step}]
        return []

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "sprint_label": self.sprint_label,
            "tickets": list(self.tickets),
            "repo": self.repo,
            "status": self.status,
            "current_issue": self.current_issue,
            "current_step": self.current_step,
            "current_steps": self.active_steps(),
            "pipeline": self.pipeline,
            "failed_issue": self.failed_issue,
            "failed_step": self.failed_step,
            "sprint_failure": self.sprint_failure,
            "sprint_failure_tests": self.sprint_failure_tests,
            "reviewer_findings": self.reviewer_findings,
            "outcomes": [o.to_dict() for o in self.outcomes],
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "remaining": self.remaining(),
            "sprint_branch": self.sprint_branch,
            "sprint_pr_number": self.sprint_pr_number,
            "sprint_pr_error": self.sprint_pr_error,
            "error": self.error,
            "step_status": self.step_status,
            "started_by": self.started_by,
            "skipped": list(self.skipped),
            "step_started_at": self.step_started_at,
            "stop_reason": self.stop_reason,
            "stop_on_failure": self.stop_on_failure,
            "failed_tickets": list(self.failed_tickets),
            "dependency_skipped": list(self.dependency_skipped),
            "summary_issue_number": self.summary_issue_number,
            "summary_issue_url": self.summary_issue_url,
            "summary_issue_error": self.summary_issue_error,
            "reviewer_follow_ups": list(self.reviewer_follow_ups),
            "reviewer_warning": self.reviewer_warning,
            "cwd": self.cwd,
            "resumed_from": self.resumed_from,
            "resumed_at": self.resumed_at,
            "resumed_by": self.resumed_by,
            "restart_pending_resume": self.restart_pending_resume,
            "provider": self.provider,
        }

    def remaining(self) -> list[int]:
        done = {o.issue for o in self.outcomes if o.step == "tester" and o.ok}
        done |= set(self.skipped)
        return [t for t in self.tickets if t not in done]


_COMMANDER_ROOT = Path(__file__).resolve().parent.parent.parent


def runtime_dir(repo_root: Path) -> Path:
    return repo_root / ".commander" / RUNTIME_DIRNAME


def run_path(run_id: str, repo_root: Path) -> Path:
    return runtime_dir(repo_root) / f"dispatch-{run_id}.json"


def dispatch_log_path(run_id: str, issue: int, step: str, repo_root: Path) -> Path:
    """Live agent output for one step: ``.commander/logs/dispatch/<run>/<issue>-<step>.log``."""
    return repo_root / ".commander" / "logs" / "dispatch" / run_id / f"{int(issue)}-{step}.log"


def render_stream_line(line: str) -> list[str]:
    """Readable text lines for one stream-json event (non-JSON passes through)."""
    line = (line or "").strip()
    if not line:
        return []
    try:
        ev = json.loads(line)
    except ValueError:
        return [line]
    if not isinstance(ev, dict):
        return [line]
    out: list[str] = []
    kind = ev.get("type")
    msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
    content = msg.get("content")
    if kind == "system":
        out.append(f"[system] {ev.get('subtype', '')} model={ev.get('model', '')}".rstrip())
    elif kind in ("assistant", "user") and isinstance(content, list):
        for blk in content:
            if not isinstance(blk, dict):
                continue
            bt = blk.get("type")
            if bt == "text":
                out.append(f"[{kind}] {blk.get('text', '')}")
            elif bt == "tool_use":
                out.append(f"[tool] {blk.get('name', '')} {json.dumps(blk.get('input', {}))[:300]}")
            elif bt == "tool_result":
                c = blk.get("content")
                if isinstance(c, list):
                    c = " ".join(str(x.get("text", "")) for x in c if isinstance(x, dict))
                out.append(f"[result] {str(c)[:300]}")
    elif kind == "result":
        out.append(f"[done] {ev.get('subtype', '')} is_error={bool(ev.get('is_error'))}")
    else:
        out.append(f"[{kind}]")
    return [ln for o in out for ln in str(o).splitlines() or [""]]


def tail_dispatch_log(run_id: str, issue: int, step: str, repo_root: Path,
                      tail: int = 200) -> Optional[list[str]]:
    """Last ``tail`` readable lines of a step log, or None when no log exists."""
    path = dispatch_log_path(run_id, issue, step, repo_root)
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    lines: list[str] = []
    for ln in raw.splitlines():
        lines.extend(render_stream_line(ln))
    return lines[-max(1, int(tail)):]


def _result_line(stream: str) -> str:
    """The stream's final ``type: result`` event, the envelope judge_agent_result reads."""
    for ln in reversed((stream or "").splitlines()):
        ln = ln.strip()
        if ln.startswith("{") and ln.endswith("}"):
            try:
                ev = json.loads(ln)
            except ValueError:
                continue
            if isinstance(ev, dict) and ev.get("type") == "result":
                return ln
    return ""


def stop_flag_path(run_id: str, repo_root: Path) -> Path:
    return runtime_dir(repo_root) / f"dispatch-{run_id}.stop"


def derive_stop_reason(data: dict) -> Optional[str]:
    """Stop reason for a run record, or None while it is still active (#2696).

    One of ``completed``, ``failed:<issue>/<step>``, ``stopped_by_user``,
    ``stalled``, ``server_restart``, ``crashed``. Works for dispatch and
    overnight records; an explicit ``stop_reason`` always wins.
    """
    if data.get("stop_reason"):
        return data["stop_reason"]
    status = data.get("status")
    if status in ("done",):
        return "completed"
    if status == "stopped":
        return "stopped_by_user"
    if status == "interrupted":
        return "server_restart"
    if status in ("failed", "exhausted"):
        if str(data.get("error") or "").startswith("runner crashed"):
            return "crashed"
        issue = data.get("failed_issue", data.get("last_failed_issue"))
        step = data.get("failed_step")
        if issue is not None and step:
            return f"failed:{issue}/{step}"
        if issue is None and step:  # wrap-up step failure: no ticket
            return f"failed:0/{step}"
        if status == "failed":
            outs = [o for o in data.get("outcomes") or [] if not o.get("ok")]
            if outs:
                return f"failed:{outs[-1].get('issue')}/{outs[-1].get('step')}"
            return "crashed"
        return "stalled"
    return None


_SAVE_LOCK = threading.Lock()  # pipelined runs save from two worker threads


def save_run(run: DispatchRun, repo_root: Path) -> Path:
    with _SAVE_LOCK:
        return _save_run_locked(run, repo_root)


def _save_run_locked(run: DispatchRun, repo_root: Path) -> Path:
    if run.stop_reason is None and run.status in ("done", "failed", "stopped", "interrupted"):
        run.stop_reason = derive_stop_reason(run.to_dict())
    path = run_path(run.run_id, repo_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Atomic write: a concurrent poll must never read a partial file.
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(run.to_dict(), indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return path


def load_run(run_id: str, repo_root: Path) -> Optional[dict]:
    path = run_path(run_id, repo_root)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


_ACTIVE_DISPATCH_STATUSES = frozenset({"queued", "running"})


def list_dispatch_runs(
    repo_root: Path,
    *,
    statuses: Optional[set[str] | frozenset[str]] = None,
    sprint_label: Optional[str] = None,
    repo: Optional[str] = None,
) -> list[dict]:
    """Load ``dispatch-*.json`` records under ``.commander/runtime`` (#2355).

    Local files only — no GitHub. ``statuses`` defaults to active
    (``queued`` / ``running``). Matching is exact on ``sprint_label`` when
    given; ``repo`` matches the stored ``repo`` field (owner/repo) when given.
    """
    wanted = statuses if statuses is not None else _ACTIVE_DISPATCH_STATUSES
    # Dispatch writes run files under the *Commander* repo root, but callers
    # pass the target project's root (cross-project dispatch). Scan both so a
    # run is found wherever it was written; de-duplicate by run_id.
    roots = [runtime_dir(repo_root)]
    commander_rt = runtime_dir(_COMMANDER_ROOT)
    if commander_rt not in roots:
        roots.append(commander_rt)
    paths: list[Path] = []
    for root in roots:
        if root.is_dir():
            paths.extend(sorted(root.glob("dispatch-*.json")))
    if not paths:
        return []
    out: list[dict] = []
    seen_ids: set[str] = set()
    for path in paths:
        if path.name.endswith(".stop"):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        rid = data.get("run_id")
        if rid in seen_ids:
            continue
        if rid:
            seen_ids.add(rid)
        if wanted is not None and data.get("status") not in wanted:
            continue
        if sprint_label is not None and data.get("sprint_label") != sprint_label:
            continue
        if repo is not None:
            run_repo = data.get("repo") or ""
            if run_repo and run_repo != repo and not _repo_aliases_match(run_repo, repo):
                continue
        out.append(data)
    return out


def _repo_aliases_match(a: str, b: str) -> bool:
    """True when owner/repo and bare slug refer to the same project."""
    a = (a or "").strip()
    b = (b or "").strip()
    if not a or not b:
        return False
    if a == b:
        return True
    return a.split("/")[-1] == b.split("/")[-1]


def dispatch_live_fields(run: dict) -> dict:
    """Compact dispatch block for Running / live snapshots (#2355).

    Clients that need tick-level progress should poll
    ``GET /api/sprints/dispatch/{run_id}`` — SSE may also emit ``dispatch``
    events when the JSON file changes, but polling is the supported contract.
    """
    run_id = run.get("run_id")
    return {
        "run_id": run_id,
        "status": run.get("status"),
        "current_issue": run.get("current_issue"),
        "current_step": run.get("current_step"),
        "current_steps": list(run.get("current_steps") or []),
        "pipeline": bool(run.get("pipeline")),
        "step_status": run.get("step_status"),
        "failed_issue": run.get("failed_issue"),
        "sprint_failure": run.get("sprint_failure"),
        "sprint_failure_tests": run.get("sprint_failure_tests"),
        "tickets": list(run.get("tickets") or []),
        "remaining": list(run.get("remaining") or []),
        "outcomes": list(run.get("outcomes") or [])[-10:],
        "started_at": run.get("started_at"),
        "finished_at": run.get("finished_at"),
        "poll_url": f"/api/sprints/dispatch/{run_id}" if run_id else None,
        "summary_issue_number": run.get("summary_issue_number"),
        "summary_issue_url": run.get("summary_issue_url"),
        "summary_issue_error": run.get("summary_issue_error"),
        "reviewer_findings": run.get("reviewer_findings"),
        "reviewer_follow_ups": run.get("reviewer_follow_ups") or [],
        "reviewer_warning": run.get("reviewer_warning"),
        "provider": run.get("provider"),
    }


def pid_path(run_id: str, repo_root: Path, step: Optional[str] = None) -> Path:
    """Agent pid file. Pipelined runs keep one per step (two agents at once)."""
    suffix = f"-{step}" if step else ""
    return runtime_dir(repo_root) / f"dispatch-{run_id}{suffix}.pid"


def _run_pids(run_id: str, repo_root: Path) -> list[int]:
    """Pids of every live agent of a run: registered procs first, else pid files."""
    pids = [p.pid for k, p in list(_ACTIVE_PROCS.items())
            if k == run_id or k.startswith(run_id + ":")]
    if pids:
        return pids
    files = [pid_path(run_id, repo_root)] + [
        pid_path(run_id, repo_root, s) for s in STEPS]
    for f in files:
        try:
            pids.append(int(f.read_text().strip()))
        except (OSError, ValueError):
            pass
    return pids


# Live agent processes by run id (this server process only) and the run the
# current worker thread is executing, so default_spawn can register its child
# without a spawn-signature change (custom spawns in tests stay valid).
_ACTIVE_PROCS: dict[str, "subprocess.Popen"] = {}
_CURRENT = threading.local()



def _kill_group(pid: int, sig: int = signal.SIGTERM) -> bool:
    """Signal a process group; False when it is already gone."""
    try:
        os.killpg(pid, sig)
        return True
    except (ProcessLookupError, PermissionError):
        return False
    except OSError:
        return False


def request_stop(run_id: str, repo_root: Path) -> bool:
    """Ask a run to stop. Returns False if unknown.

    Writes the stop flag (honoured at the next step boundary) and signals the
    running agent's process group so a long step ends promptly (#2415).
    """
    if load_run(run_id, repo_root) is None:
        return False
    path = stop_flag_path(run_id, repo_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_now(), encoding="utf-8")
    for pid in _run_pids(run_id, repo_root):
        _kill_group(pid)
    return True


def pause_flag_path(run_id: str, repo_root: Path) -> Path:
    return runtime_dir(repo_root) / f"dispatch-{run_id}.pause"


def skip_flag_path(run_id: str, repo_root: Path) -> Path:
    return runtime_dir(repo_root) / f"dispatch-{run_id}.skip"


def pause_requested(run_id: str, repo_root: Path) -> bool:
    return pause_flag_path(run_id, repo_root).exists()


def skip_requested(run_id: str, repo_root: Path) -> bool:
    return skip_flag_path(run_id, repo_root).exists()


def _clear_flag(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def request_pause(run_id: str, repo_root: Path) -> bool:
    """Ask a run to pause once the current ticket finishes (#2500). Idempotent."""
    if load_run(run_id, repo_root) is None:
        return False
    path = pause_flag_path(run_id, repo_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(_now(), encoding="utf-8")
    return True


def request_skip(run_id: str, repo_root: Path) -> bool:
    """Abandon the ticket being worked on and move to the next (#2500).

    Writes the skip flag and signals the running agent's process group.
    """
    if load_run(run_id, repo_root) is None:
        return False
    path = skip_flag_path(run_id, repo_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_now(), encoding="utf-8")
    for pid in _run_pids(run_id, repo_root):
        _kill_group(pid)
    return True


def _shared_progress(repo: Optional[str], label: Optional[str]) -> Optional[dict]:
    """Server-side {done, total} shared by every progress surface (#2925)."""
    try:
        from routers.counts_service import sprint_progress_for  # noqa: PLC0415
        return sprint_progress_for(repo, label)
    except Exception:  # noqa: BLE001 — progress is advisory; never break run_state
        return None


def run_state(run_id: str, repo_root: Path) -> Optional[dict]:
    """Run record plus the derived fields the Run header needs (#2500)."""
    data = load_run(run_id, repo_root)
    if data is None:
        return None
    data = dict(data)
    tickets = list(data.get("tickets") or [])
    outcomes = data.get("outcomes") or []
    skipped = set(data.get("skipped") or [])
    done = {o.get("issue") for o in outcomes if o.get("step") == "tester" and o.get("ok")}
    terminal = data.get("status") in ("done", "failed", "stopped", "interrupted")
    statuses = []
    for t in tickets:
        if t in skipped:
            st = "skipped"
        elif t in done:
            st = "done"
        elif t == data.get("failed_issue"):
            st = "failed"
        elif not terminal and (t == data.get("current_issue")
                               or t in {c.get("issue") for c in data.get("current_steps") or []}):
            st = "running"
        else:
            st = "queued"
        statuses.append({"issue": t, "status": st})
    counts = {k: sum(1 for x in statuses if x["status"] == k)
              for k in ("done", "failed", "skipped", "running", "queued")}
    counts["remaining"] = counts["running"] + counts["queued"]
    counts["total"] = len(tickets)
    data["ticket_statuses"] = statuses
    data["progress"] = _shared_progress(data.get("repo"), data.get("sprint_label"))
    data["ticket_titles"] = _ticket_titles(data.get("repo"), tickets)
    data["counts"] = counts
    data["pause_pending"] = (
        data.get("status") in _ACTIVE_DISPATCH_STATUSES and pause_requested(run_id, repo_root)
    )
    data["overnight_retries"] = _overnight_retries(run_id, repo_root)
    data["ticket_sizes"] = _ticket_sizes(data.get("repo"), tickets)
    data["kind"] = "overnight" if _owned_by_overnight(run_id, repo_root) else "dispatch"
    return data


def _ticket_titles(repo: Optional[str], tickets: list[int]) -> dict:
    """Issue titles from the local issues mirror (zero GitHub calls); {} on any failure."""
    if not repo or not tickets:
        return {}
    try:
        import db as _db  # noqa: PLC0415

        wanted = {int(t) for t in tickets}
        return {str(i["number"]): i.get("title") or ""
                for i in _db.get_mirrored_issues(repo) if i.get("number") in wanted}
    except Exception:  # noqa: BLE001
        return {}


def _ticket_sizes(repo: Optional[str], tickets: list[int]) -> dict:
    """Size letter (S/M/L/XL) per ticket from `size-*` mirror labels; {} on any failure (#2910)."""
    if not repo or not tickets:
        return {}
    try:
        import db as _db  # noqa: PLC0415

        wanted = {int(t) for t in tickets}
        out: dict = {}
        for i in _db.get_mirrored_issues(repo):
            if i.get("number") not in wanted:
                continue
            for lb in i.get("labels") or []:
                name = lb.get("name") if isinstance(lb, dict) else str(lb)
                m = re.fullmatch(r"size-(XS|S|M|L|XL)", name or "", re.I)
                if m:
                    out[str(i["number"])] = m.group(1).upper()
                    break
        return out
    except Exception:  # noqa: BLE001
        return {}


def _owned_by_overnight(run_id: str, repo_root: Path) -> bool:
    """True when an overnight babysitter record lists this run (#2910)."""
    for root in {runtime_dir(repo_root), runtime_dir(_COMMANDER_ROOT)}:
        if not root.is_dir():
            continue
        for f in root.glob("overnight-*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if isinstance(d, dict) and run_id in (d.get("dispatch_run_ids") or []):
                return True
    return False


def _overnight_retries(run_id: str, repo_root: Path) -> int:
    """Retries used by the overnight babysitter that owns this run; 0 if none."""
    best = 0
    roots = {runtime_dir(repo_root), runtime_dir(_COMMANDER_ROOT)}
    for root in roots:
        if not root.is_dir():
            continue
        for f in root.glob("overnight-*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if isinstance(d, dict) and run_id in (d.get("dispatch_run_ids") or []):
                best = max(best, int(d.get("attempt") or 0))
    return best


def _failure_event_type(detail) -> str:
    """Classify a failure message: heartbeat expiry / timeout / generic failure."""
    text = str(detail or "")
    if "no output or heartbeat" in text:
        return "heartbeat_expired"
    if "exceeded" in text and text.rstrip().endswith("s"):
        return "timeout"
    return "failure"


def run_events(run_id: str, repo_root: Path) -> Optional[list[dict]]:
    """Chronological event list for the Run view timeline (#2502).

    Derived from existing records only: the run file (dispatcher, failed step
    outcomes, runner error) and the overnight babysitter file that owns the run.
    A run that is not the first in its babysitter's ``dispatch_run_ids`` was
    started by a reset, so that run's ``started_at`` is the reset time.
    Returns None for an unknown run.
    """
    data = load_run(run_id, repo_root)
    if data is None:
        return None
    events: list[dict] = []
    started = data.get("started_at") or ""
    events.append({
        "type": "dispatched", "at": started,
        "dispatcher": data.get("started_by") or "unknown",
        "message": "",
    })
    roots = {runtime_dir(repo_root), runtime_dir(_COMMANDER_ROOT)}
    seen: set[str] = set()
    for root in roots:
        if not root.is_dir():
            continue
        for f in sorted(root.glob("overnight-*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            ids = (d.get("dispatch_run_ids") or []) if isinstance(d, dict) else []
            key = str(d.get("overnight_id") or f.name) if isinstance(d, dict) else f.name
            if run_id in ids and key not in seen:
                seen.add(key)
                idx = ids.index(run_id)
                if idx > 0:
                    prev = load_run(ids[idx - 1], repo_root) or {}
                    issue = prev.get("failed_issue")
                    events.append({
                        "type": "babysitter_reset", "at": started,
                        "dispatcher": "",
                        "message": (f"Reset #{issue} after failure (retry {idx})"
                                    if issue is not None else f"Retry {idx}"),
                    })
    for o in data.get("outcomes") or []:
        if not o.get("ok"):
            events.append({
                "type": _failure_event_type(o.get("detail")), "at": o.get("finished_at") or "",
                "dispatcher": "",
                "message": f"#{o.get('issue')} {o.get('step')}: {(o.get('detail') or '').strip()}".strip(),
            })
    if data.get("error"):
        events.append({
            "type": _failure_event_type(data["error"]), "at": data.get("finished_at") or "",
            "dispatcher": "", "message": str(data["error"]).strip(),
        })
    # Stable sort: chronological; equal/blank timestamps keep insertion order
    # (dispatched first, so it always leads).
    events.sort(key=lambda e: e["at"] or "")
    return events


def stop_requested(run_id: str, repo_root: Path) -> bool:
    return stop_flag_path(run_id, repo_root).exists()


def clear_stop_flag(run_id: str, repo_root: Path) -> None:
    try:
        stop_flag_path(run_id, repo_root).unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


@dataclass
class ProjectDispatchConfig:
    """Per-step dispatch settings read from a project's .commander/sprint.yaml.

    Cross-project dispatch cannot use commander's `/coder` and `/tester` slash
    commands: those live in commander's own `.claude/commands/`, and a target
    repo has no such directory. Run 94914e4a8e47 failed for exactly that reason
    (issue #2325). Each project already declares plain prompt templates, and a
    separate worktree per step, so read them.
    """

    repo_name: str
    coder_prompt: str
    tester_prompt: str
    coder_worktree: Path
    tester_worktree: Path
    coder_model: Optional[str] = None
    reviewer_model: Optional[str] = None
    documentor_model: Optional[str] = None
    # Interpreter for the project's own test suite (sprint.yaml ``tests.python``).
    # The sprint-PR gate must not run a target project's tests with commander's
    # venv — the project's dependencies are not installed there.
    test_python: Optional[str] = None
    # sprint.yaml ``dispatch.pipeline`` — coder on N+1 while the tester verifies N (#2510).
    pipeline: bool = False

    def prompt_for(self, step: str, issue_url: str) -> str:
        template = self.coder_prompt if step == "coder" else self.tester_prompt
        return template.replace("{issue_url}", issue_url)

    def worktree_for(self, step: str) -> Path:
        # Wrap-up steps (reviewer/documentor) run against the coder worktree —
        # that is where the sprint branch tip lives for the sprint→develop PR.
        if step in ("reviewer", "documentor"):
            return self.coder_worktree
        return self.coder_worktree if step == "coder" else self.tester_worktree

    def model_for(self, step: str) -> Optional[str]:
        if step == "coder":
            return self.coder_model
        if step == "reviewer":
            return self.reviewer_model
        if step == "documentor":
            return self.documentor_model
        return None


class DispatchConfigError(RuntimeError):
    """Raised when a project cannot be dispatched. Never falls back silently."""


def load_project_config(project_root: Path) -> ProjectDispatchConfig:
    """Load dispatch settings for a project, or fail loudly.

    A missing config, template, or worktree raises. It must never degrade into
    a default that silently does nothing — that is the failure mode #2325 exists
    to remove.
    """
    import yaml

    from services.sprint_manager.commander_paths import discover_commander_dir

    commander_dir = discover_commander_dir(project_root)
    path = commander_dir / "sprint.yaml"
    if not path.exists():
        raise DispatchConfigError(
            f"no sprint.yaml found for {project_root} (looked in {commander_dir}) — "
            "dispatch needs the project's prompt templates and worktrees"
        )

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:
        raise DispatchConfigError(f"could not parse {path}: {exc}") from exc

    agents = data.get("agents") or {}
    worktrees = data.get("worktrees") or {}
    agent_config = data.get("agent_config") or {}

    missing = [
        key for key, val in (
            ("agents.coder_prompt_template", agents.get("coder_prompt_template")),
            ("agents.tester_prompt_template", agents.get("tester_prompt_template")),
            ("worktrees.coder", worktrees.get("coder")),
            ("worktrees.tester", worktrees.get("tester")),
        ) if not val
    ]
    if missing:
        raise DispatchConfigError(f"{path} is missing: {', '.join(missing)}")

    return ProjectDispatchConfig(
        repo_name=data.get("repo_name", ""),
        coder_prompt=agents["coder_prompt_template"],
        tester_prompt=agents["tester_prompt_template"],
        coder_worktree=Path(worktrees["coder"]),
        tester_worktree=Path(worktrees["tester"]),
        coder_model=agent_config.get("coder_model"),
        reviewer_model=agent_config.get("reviewer_model"),
        documentor_model=agent_config.get("documentor_model"),
        test_python=((data.get("tests") or {}).get("python") or None),
        pipeline=bool((data.get("dispatch") or {}).get("pipeline")),
    )


def resolve_test_python(config: Optional["ProjectDispatchConfig"]) -> Optional[str]:
    """Interpreter for running a project's suite, or None for ``sys.executable``.

    Order: sprint.yaml ``tests.python``; then ``venv/bin/python`` or
    ``.venv/bin/python`` in the coder worktree; else None (commander's own
    interpreter, which is right for commander itself).
    """
    if config is None:
        return None
    if config.test_python:
        return str(Path(config.test_python).expanduser())
    for rel in ("venv/bin/python", ".venv/bin/python"):
        cand = config.coder_worktree / rel
        if cand.exists():
            return str(cand)
    return None


def sprint_branch_instructions(step: str, sprint_branch: str) -> str:
    """Branch rules appended to coder/tester prompts when a sprint branch is active.

    Projects other than commander have no ``start_feature.py`` /
    ``finish_feature.py`` to auto-detect ``sprint/sprint-N``; their prompts and
    CLAUDE.md say "develop". Without this, tickets landed straight on develop and
    the sprint→develop PR was empty (#2329 model, cross-project).
    """
    if step == "coder":
        return (
            f"SPRINT BRANCH: this sprint integrates on `{sprint_branch}`, not develop. "
            f"Create your feature branch from it: `git fetch origin && git checkout -b "
            f"feature/<N>-<slug> origin/{sprint_branch}`. If the feature branch already "
            f"exists, make sure it is based on `{sprint_branch}`. This overrides any "
            "'branch off develop' wording above or in CLAUDE.md."
        )
    if step == "tester":
        return (
            f"SPRINT BRANCH: this sprint integrates on `{sprint_branch}`, not develop. "
            f"On pass, merge the feature branch into `{sprint_branch}` "
            f"(`git fetch origin && git checkout {sprint_branch} && git pull --ff-only origin "
            f"{sprint_branch} && git merge --no-ff <feature-branch> && git push origin "
            f"{sprint_branch}`), never into develop, and compare test results against "
            f"`{sprint_branch}`. Do not open a PR — dispatch opens the single "
            f"{sprint_branch} → develop PR when the sprint finishes. This overrides any "
            "'merge to develop' wording above or in CLAUDE.md."
        )
    return ""


def build_agent_env(step: str, issue: int, extra: Optional[dict] = None) -> dict:
    """Environment for a dispatched `claude -p` subprocess.

    Strips ANTHROPIC_API_KEY so the CLI authenticates via the Claude.ai
    subscription rather than metered API billing. CLAUDE.md's pricing table says
    coder and tester runs are subscription-funded and cost $0.00; inheriting the
    key silently contradicts that. Six other agent-spawning call sites already do
    this — startup.py, backlog_triage.py, estimate_issue.py, model_routing.py,
    fill_acceptance_criteria.py and sprint_estimator.py — and dispatch was the
    only one that did not (issue #2334).

    The symptom when it is inherited: `claude -p` exits with api_error_status 400
    and "Credit balance is too low", because the configured key is unfunded. That
    is the benign outcome — a funded key would have billed every dispatched agent
    against a policy that says they are free, with no signal anywhere.

    Returns a copy; the parent process environment is never modified.
    """
    from services.sprint_manager.agent_cli import agent_env

    env = agent_env()
    # Hook telemetry attributes the session from these; without them a run lands
    # unattributed and the Running view cannot show it.
    env["CLAUDE_AGENT_ROLE"] = step
    env["CLAUDE_AGENT_ISSUE"] = str(issue)
    if extra:
        env.update({k: str(v) for k, v in extra.items()})
    return env


_REVIEWER_LINE_RE = re.compile(
    r"Reviewer complete:\s*(\d+)\s+blockers?,\s*(\d+)\s+suggestions?,\s*"
    r"(\d+)\s+nits?,\s*(\d+)\s+follow-up tickets? opened"
    r"(?:,\s*(\d+)\s+design gaps?)?",
    re.IGNORECASE,
)


def parse_reviewer_line(text: str) -> Optional[dict]:
    """Parse the reviewer's ``Reviewer complete: ...`` line (issue #2490).

    The ``, <G> design gaps`` suffix is optional (defaults to 0). Returns None
    when no such line is present.
    """
    m = None
    for m in _REVIEWER_LINE_RE.finditer(text or ""):
        pass
    if m is None:
        return None
    b, sg, n, f, g = m.groups()
    return {
        "blockers": int(b), "suggestions": int(sg), "nits": int(n),
        "follow_ups": int(f), "design_gaps": int(g or 0),
    }


_FOLLOW_UPS_RE = re.compile(r"Follow-up tickets?:\s*([^\n]*)", re.IGNORECASE)


def parse_follow_up_tickets(text: str) -> list[int]:
    """Issue numbers from the reviewer's optional ``Follow-up tickets: #1, #2`` line (#2959)."""
    m = None
    for m in _FOLLOW_UPS_RE.finditer(text or ""):
        pass
    if m is None:
        return []
    return [int(n) for n in re.findall(r"#(\d+)", m.group(1))]


NO_FINDINGS_DETAIL = "reviewer produced no findings line"
REVIEW_POSTED_WARNING = "review posted, counts unknown"
REVIEW_COMMENT_MARKER = "Code Reviewer Report"
REVIEW_RESULT_FILENAME = "reviewer-result.json"
_REVIEW_COUNT_KEYS = ("blockers", "suggestions", "nits", "follow_ups", "design_gaps")
_NOT_COMPLETE_RE = re.compile(r"\b(?:is|are|was|were)\s+not\s+complete\b", re.IGNORECASE)
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def validate_reviewer_result(data) -> Optional[dict]:
    """Normalise a structured reviewer result, or None when it is invalid (#3082).

    Required: ``complete`` (bool) and integer ``blockers``, ``suggestions``,
    ``nits``, ``follow_ups``, ``design_gaps``. ``follow_ups`` may also be a list
    of issue numbers (its length is the count).
    """
    if not isinstance(data, dict) or not isinstance(data.get("complete"), bool):
        return None
    out: dict = {"complete": data["complete"]}
    for key in _REVIEW_COUNT_KEYS:
        val = data.get(key)
        if key == "follow_ups" and isinstance(val, list):
            if not all(isinstance(n, int) and not isinstance(n, bool) for n in val):
                return None
            out["follow_up_tickets"] = list(val)
            val = len(val)
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            return None
        out[key] = val
    return out


def parse_reviewer_result(text: str, result_file: Optional[Path] = None) -> Optional[dict]:
    """Structured reviewer result from the result file, else a JSON block in ``text``.

    Never matches prose: a sentence is not a result (#3082).
    """
    if result_file is not None:
        try:
            got = validate_reviewer_result(
                json.loads(Path(result_file).read_text(encoding="utf-8")))
            if got is not None:
                return got
        except (OSError, ValueError):
            pass
    got = None
    for m in _JSON_FENCE_RE.finditer(text or ""):
        try:
            cand = validate_reviewer_result(json.loads(m.group(1)))
        except ValueError:
            continue
        if cand is not None:
            got = cand
    return got


def reviewer_says_not_complete(text: str) -> bool:
    """True when the reviewer's prose says the sprint "is not complete" (#3082)."""
    return bool(_NOT_COMPLETE_RE.search(text or ""))


def review_comment_exists(run: "DispatchRun") -> bool:
    """True when a review comment is already posted on the sprint summary issue."""
    if not run.summary_issue_number or not run.repo:
        return False
    try:
        import github_client  # noqa: PLC0415

        raw = github_client._run("issue", "view", str(run.summary_issue_number),
                                 "--repo", run.repo, "--json", "comments")
        comments = json.loads(raw).get("comments") or []
        return any(REVIEW_COMMENT_MARKER in (c.get("body") or "") for c in comments)
    except Exception:  # noqa: BLE001
        return False


def build_reviewer_result_retry_prompt(run: "DispatchRun", result_file: Path) -> str:
    """Prompt asking the reviewer for only its result, without reviewing again."""
    return (
        f"You already reviewed {run.repo} / {run.sprint_label} and posted the review. "
        "Do NOT review again, do not post another comment and do not open tickets.\n"
        f"Write only your result as JSON to {result_file} with exactly these keys: "
        '{"complete": true|false, "blockers": N, "suggestions": N, "nits": N, '
        '"follow_ups": N, "design_gaps": N}. '
        "`complete` is false when the sprint is not complete. Then exit.\n"
    )


def _review_soft_fail() -> bool:
    """``COMMANDER_REVIEW_SOFT_FAIL=1`` downgrades a missing findings line to a warning.

    Default (unset): a missing ``Reviewer complete:`` line FAILS the step and
    blocks the sprint PR.
    """
    return _env_flag_truthy("COMMANDER_REVIEW_SOFT_FAIL")


def reviewer_refs(run: "DispatchRun", cwd: Optional[Path] = None) -> dict:
    """Inputs the reviewer agent requires (#2959 AC1).

    ``BASE_REF`` is ``git merge-base origin/develop origin/<sprint branch>``;
    ``HEAD_REF`` is ``origin/<sprint branch>``. Both are remote refs so the
    reviewer never reads a shared working tree. ``BASE_REF`` is empty when git
    cannot resolve it (the reviewer then reports the reason).
    """
    refs = {
        "REPO": run.repo or "",
        "SPRINT_LABEL": run.sprint_label,
        "SPRINT_SUMMARY_ISSUE": str(run.summary_issue_number or ""),
        "SPRINT_BRANCH": run.sprint_branch or "",
        "BASE_REF": "",
        "HEAD_REF": f"origin/{run.sprint_branch}" if run.sprint_branch else "",
    }
    if run.sprint_branch:
        try:
            subprocess.run(["git", "fetch", "-q", "origin"], cwd=cwd,
                           capture_output=True, text=True, timeout=120)
            res = subprocess.run(
                ["git", "merge-base", "origin/develop", refs["HEAD_REF"]],
                cwd=cwd, capture_output=True, text=True, timeout=30)
            if res.returncode == 0:
                refs["BASE_REF"] = res.stdout.strip()
        except Exception:  # noqa: BLE001
            pass
    return refs


def reviewer_env(repo: Optional[str]) -> dict:
    """Env for the wrap-up reviewer's visual gap review (issue #2490).

    ``AGENT_BROWSER`` is always set (``1``/``0`` from
    ``agent_browser_runner.is_available()``). ``UAT_BASE_URL`` and
    ``UAT_DEPLOYED_SHA`` come from the project's uat deploy config; when UAT
    cannot be resolved they are omitted so the reviewer records a SKIP.
    """
    from services.sprint_manager import agent_browser_runner

    try:
        available = bool(agent_browser_runner.is_available())
    except Exception:
        available = False
    out = {"AGENT_BROWSER": "1" if available else "0"}
    try:
        out.update(_uat_deploy_info(repo))
    except Exception:
        pass
    return out


def _uat_deploy_info(repo: Optional[str]) -> dict:
    """``UAT_BASE_URL`` / ``UAT_DEPLOYED_SHA`` from the deploy config's uat env."""
    from services.sprint_manager import deploy_actions
    from services.sprint_manager import settings_repo
    from services.sprint_manager.deploy_config_schema import (
        DEPLOY_CONFIG_KEY, merge_seed, port_value, seed_for,
    )

    if not repo:
        return {}
    name = repo.split("/")[-1]
    stored = settings_repo.get_setting_scoped("project", DEPLOY_CONFIG_KEY, project=repo)
    entry = deploy_actions.get_env_entry(merge_seed(seed_for(name), stored or {}), "uat")
    if not entry or entry.get("host") != "local":
        return {}
    info: dict = {}
    port = port_value("uat", entry.get("port"))
    if port:
        info["UAT_BASE_URL"] = f"http://localhost:{port}"
    workdir = entry.get("working_dir")
    if not workdir:
        base = Path.home() / "dev" / name
        shared = entry.get("shared_working_dir") or "uat"
        workdir = str(base / shared)
    if Path(workdir).is_dir():
        res = subprocess.run(
            deploy_actions.build_head_sha_command(),
            capture_output=True, text=True, cwd=workdir, timeout=10,
        )
        sha = res.stdout.strip()
        if res.returncode == 0 and sha:
            info["UAT_DEPLOYED_SHA"] = sha
    return info


# Text an agent emits when it did not actually do the work. `claude -p` exits 0
# in these cases, so the exit code alone cannot be trusted (issue #2324).
_FAILURE_MARKERS = (
    "unknown command",
    "did you mean",
    "no such command",
)


# ── Telemetry (#2695) ────────────────────────────────────────────────────────
# Every spawned step is recorded in agent_runs with real seconds and the input /
# output tokens the agent reported, keyed by run_id + sprint + project.

_STEP_AGENT = {"documentor": "documenter"}  # run-stats names the agent "documenter"


def report_usage(input_tokens: int = 0, output_tokens: int = 0,
                 duration_s: Optional[float] = None) -> None:
    """Called by a spawn (real or fake) to report the usage of the step it ran."""
    _CURRENT.last_usage = {
        "input_tokens": int(input_tokens or 0),
        "output_tokens": int(output_tokens or 0),
        "duration_s": duration_s,
    }


def usage_from_envelope(stdout: str) -> Optional[dict]:
    """Extract input/output tokens from the agent's JSON result envelope."""
    for line in reversed((stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                env = json.loads(line)
            except ValueError:
                continue
            usage = env.get("usage") if isinstance(env, dict) else None
            if not isinstance(usage, dict):
                return None
            dur = env.get("duration_ms")
            return {
                "input_tokens": int(usage.get("input_tokens") or 0),
                "output_tokens": int(usage.get("output_tokens") or 0),
                "duration_s": (dur / 1000.0) if isinstance(dur, (int, float)) else None,
            }
    return None


def _selected_tests(step: str, issue: int, repo_root: Path) -> Optional[list]:
    """Tests the per-ticket tester selected, from finish_feature's sidecar (#2707)."""
    if step != "tester":
        return None
    from services.sprint_manager.affected_tests import load_selection

    data = load_selection(repo_root, issue)
    return list(data["selected"]) if data else None


def _record_step_telemetry(run: "DispatchRun", step: str, issue: int,
                           started_iso: str, elapsed: float, ok: bool) -> None:
    """Persist one step's real duration and token usage. Best-effort."""
    usage = getattr(_CURRENT, "last_usage", None) or {}
    _CURRENT.last_usage = None
    try:
        import math
        import db as _db  # noqa: PLC0415

        # Real wall time of the agent run; at least 1s so a ran step is never 0.
        secs = usage.get("duration_s")
        if secs is None:
            secs = elapsed
        secs = max(1, int(math.ceil(secs)))
        in_tok = int(usage.get("input_tokens") or 0)
        out_tok = int(usage.get("output_tokens") or 0)
        agent = _STEP_AGENT.get(step, step)
        rid = _db.record_agent_start(
            issue, run.sprint_label, agent,
            started_at=started_iso, project=run.repo,
            dispatch_run_id=run.run_id,
        )
        _db.record_agent_finish(
            issue, run.sprint_label, agent,
            duration_seconds=secs,
            outcome="completed" if ok else "failed",
            total_tokens=in_tok + out_tok, run_id=rid,
            input_tokens=in_tok, output_tokens=out_tok,
        )
    except Exception:  # noqa: BLE001 — telemetry must never fail a dispatch
        pass


STOPPED_FROM_OUTSIDE = "stopped from outside"


def _external_signal(returncode: int) -> int:
    """Signal number behind an exit code, or 0 for an ordinary exit (#3079).

    Commander's own stop, timeout and stall kills return before the exit code
    is judged, so any signal seen here came from someone else.
    """
    if returncode < 0:
        return -returncode
    if 129 <= returncode <= 159:
        return returncode - 128
    return 0


def judge_agent_result(returncode: int, stdout: str, stderr: str) -> tuple[bool, str]:
    """Decide whether an agent run actually succeeded.

    `claude -p` exits **0** when the prompt names a command that does not exist,
    so a returncode check alone reports a no-op as a pass. Run 94914e4a8e47
    dispatched five tickets, recorded ten passing steps, and did nothing at all.

    Success is therefore read from the JSON result envelope
    (`--output-format json` gives `is_error` / `subtype` / `result`), and
    anything unparseable or ambiguous is treated as a **failure**. Unknown state
    must never resolve to success: a silent green run is worse than a loud red
    one, because nothing prompts the operator to look.
    """
    combined = ((stdout or "") + (stderr or "")).strip()
    tail = combined[-2000:]

    if returncode != 0:
        sig = _external_signal(returncode)
        if sig:
            return False, f"{STOPPED_FROM_OUTSIDE} (signal {sig}): {tail}"
        return False, f"agent exited {returncode}: {tail}"

    if not combined:
        return False, "agent produced no output"

    lowered = combined.lower()
    for marker in _FAILURE_MARKERS:
        if marker in lowered:
            return False, f"agent did not run the requested command: {tail}"

    # Parse the result envelope. The last JSON object on stdout is the result.
    envelope = None
    for line in reversed((stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                envelope = json.loads(line)
                break
            except ValueError:
                continue

    if envelope is None:
        return False, f"could not parse an agent result envelope: {tail}"

    if envelope.get("is_error"):
        return False, f"agent reported is_error: {str(envelope.get('result'))[:800]}"

    if envelope.get("subtype") and envelope.get("subtype") != "success":
        return False, f"agent subtype {envelope.get('subtype')!r}: {tail}"

    result_text = str(envelope.get("result", ""))
    detail = result_text[:2000]
    # The reviewer's summary line is the last line; keep it past truncation (#2490).
    if "Reviewer complete:" in result_text and "Reviewer complete:" not in detail:
        detail += "\n" + result_text[result_text.rfind("Reviewer complete:"):][:300]
    return True, detail


def default_spawn(
    step: str,
    issue: int,
    repo: str,
    **kwargs,
) -> tuple[bool, str]:
    """Spawn one agent step, holding an ICA slot while it runs (#2486).

    A no-op gate unless the effective provider is ``ica``. While the step waits
    for a slot, the run's ``step_status`` reads ``waiting for ICA slot``.
    """
    from services.sprint_manager import llm_slots

    run = getattr(_CURRENT, "run", None)
    repo_root = getattr(_CURRENT, "repo_root", None)

    def _set_status(value: Optional[str]) -> None:
        if run is None or repo_root is None:
            return
        run.step_status = value
        try:
            save_run(run, repo_root)
        except OSError:
            pass

    with llm_slots.gate(
        step, issue or None,
        on_wait=lambda: _set_status(llm_slots.WAIT_STATUS),
        on_acquired=lambda: _set_status(None),
        project=repo,
    ):
        ok, detail = _spawn_agent(step, issue, repo, **kwargs)
        if not ok and str(detail).startswith(STOPPED_FROM_OUTSIDE):
            # Not sent by Commander: retry the step once (#3079).
            logging.getLogger(__name__).warning(
                "#%s %s %s; retrying once", issue, step, str(detail)[:60])
            ok, detail = _spawn_agent(step, issue, repo, **kwargs)
        return ok, detail


def _hb_id(run_id: str, step: str) -> str:
    """Heartbeat key: per step when pipelined so two agents never share a file."""
    return f"{run_id}-{step}" if getattr(_CURRENT, "pipelined", False) else run_id


def _watch_agent(proc, *, timeout: int, run_id: Optional[str],
                 repo_root: Optional[Path], clock=time.time, poll_s: float = 5.0,
                 step: str = ""):
    """Wait for ``proc`` while watching for stalls (#2702).

    Returns ``(verdict, stdout, stderr)``; verdict is ``None`` (exited
    normally), ``"timeout"``, ``"stalled"`` or ``"crashed"``. Activity is the
    heartbeat file, touched by the agent's tool hooks. ``claude -p
    --output-format json`` prints only on exit, so stdout is no live signal.
    """
    started = clock()
    hb = (_stall.heartbeat_path(_hb_id(run_id, step) if run_id else str(proc.pid), repo_root)
          if repo_root else None)
    stall_minutes = _stall.get_stall_minutes()
    verdict = None
    while True:
        try:
            stdout, stderr = proc.communicate(timeout=poll_s)
            break
        except subprocess.TimeoutExpired:
            pass
        if clock() - started > timeout:
            verdict = "timeout"
        elif hb is not None:
            verdict = _stall.check_step(
                heartbeat=hb, started_at=started, pid=proc.pid,
                stall_minutes=stall_minutes, clock=clock)
        if verdict:
            _kill_group(proc.pid, signal.SIGKILL)
            stdout, stderr = proc.communicate()
            break
    # Killed by a signal nobody on our side sent: the process died on its own.
    rc = getattr(proc, "returncode", None)
    if (verdict is None and isinstance(rc, int) and rc < 0
            and not (run_id and repo_root and stop_requested(run_id, repo_root))):
        verdict = _stall.CRASHED
    if hb is not None:
        try:
            hb.unlink()
        except OSError:
            pass
    return verdict, stdout or "", stderr or ""


def _feed_stdin(proc, text: str) -> None:
    """Write *text* to the child's stdin and close it, without blocking.

    The pipe is taken off ``proc``: ``communicate()`` flushes ``proc.stdin`` and
    would raise on the one closed here.
    """
    pipe, proc.stdin = proc.stdin, None

    def _w():
        try:
            pipe.write(text)
            pipe.close()
        except (OSError, ValueError):
            pass
    threading.Thread(target=_w, daemon=True).start()


def _spawn_agent(
    step: str,
    issue: int,
    repo: str,
    *,
    cwd: Path,
    baseline_note: str,
    prompt: Optional[str] = None,
    model: Optional[str] = None,
    timeout: int = DEFAULT_AGENT_TIMEOUT,
    extra_env: Optional[dict] = None,
) -> tuple[bool, str]:
    """Spawn a Claude Code agent for one step. The privileged call lives here.

    ``prompt`` comes from the project's sprint.yaml. There is deliberately **no
    fallback** to a `/coder` slash command: those exist only inside commander,
    and falling back to one is what made run 94914e4a8e47 silently do nothing
    across five tickets (issue #2325).
    """
    if not prompt:
        raise DispatchConfigError(
            f"no prompt template supplied for the {step} step — refusing to "
            "guess. Check the project's .commander/sprint.yaml."
        )

    from services.sprint_manager.agent_cli import agent_model, claude_bin, kill_guard_args

    model = agent_model(model or DEFAULT_MODEL)
    prompt = prompt.rstrip() + "\n\n" + AGENT_PREAMBLE.format(baseline_note=baseline_note)

    env = build_agent_env(step, issue, extra_env)
    _rid = getattr(_CURRENT, "run_id", None)
    _rroot = getattr(_CURRENT, "repo_root", None)
    if _rid:
        env["COMMANDER_RUN_ID"] = _rid  # hook token rows carry the run (#2695)
        if _rroot is not None:  # hooks touch this file as a heartbeat (#2702)
            env["COMMANDER_HEARTBEAT_FILE"] = str(_stall.heartbeat_path(_hb_id(_rid, step), _rroot))

    # A bad cwd and a missing CLI both raise FileNotFoundError from the spawn;
    # tell them apart (#2415).
    if not Path(cwd).is_dir():
        return False, f"{step} agent working directory does not exist: {cwd}"

    run_id = getattr(_CURRENT, "run_id", None)
    repo_root = getattr(_CURRENT, "repo_root", None)
    # Stream the agent's stdout straight into the step log so the Run tab can
    # tail it live; the result is read back from the file afterwards.
    log_file = None
    log_start = 0
    if run_id and repo_root is not None:
        try:
            lp = dispatch_log_path(run_id, issue, step, repo_root)
            lp.parent.mkdir(parents=True, exist_ok=True)
            log_file = open(lp, "a", encoding="utf-8")
            log_start = log_file.tell()
        except OSError:
            log_file = None
    try:
        # Own session/process group so Stop can signal the whole agent tree.
        proc = subprocess.Popen(
            [
                claude_bin(), "-p",
                "--dangerously-skip-permissions",
                "--model", model,
                "--output-format", "stream-json", "--verbose",
                *kill_guard_args(),
            ],
            cwd=str(cwd), env=env,
            # The prompt goes on stdin, not argv, so it is not in the process
            # command line where a `pkill -f` pattern could match it (#3079).
            stdin=subprocess.PIPE,
            stdout=log_file if log_file is not None else subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True, start_new_session=True,
        )
        _feed_stdin(proc, prompt)
    except FileNotFoundError:
        if log_file is not None:
            log_file.close()
        return False, f"{claude_bin()} CLI not found on PATH"

    pipelined = bool(getattr(_CURRENT, "pipelined", False))
    proc_key = f"{run_id}:{step}" if (run_id and pipelined) else run_id
    pidfile_step = step if pipelined else None
    if run_id:
        _ACTIVE_PROCS[proc_key] = proc
        if repo_root is not None:
            try:
                pid_path(run_id, repo_root, pidfile_step).write_text(
                    str(proc.pid), encoding="utf-8")
            except OSError:
                pass
        # Stop may have been requested between the step-boundary check and now.
        if repo_root is not None and stop_requested(run_id, repo_root):
            _kill_group(proc.pid)
    try:
        verdict, stdout, stderr = _watch_agent(
            proc, timeout=timeout, run_id=run_id, repo_root=repo_root, step=step)
        if log_file is not None:
            log_file.close()
            try:
                with open(log_file.name, "r", encoding="utf-8", errors="replace") as fh:
                    fh.seek(log_start)
                    stdout = fh.read()
            except OSError:
                stdout = ""
        if verdict == "timeout":
            return False, f"{step} agent exceeded {timeout}s"
        if verdict in (_stall.STALLED, _stall.CRASHED):
            _CURRENT.stop_reason = verdict
            if verdict == _stall.STALLED:
                return False, (f"{step} agent produced no output or heartbeat for "
                               f"{_stall.get_stall_minutes():g} minutes; ended as stalled")
            return False, f"{step} agent process no longer exists; ended as crashed"
    finally:
        if run_id:
            _ACTIVE_PROCS.pop(proc_key, None)
            if repo_root is not None:
                try:
                    pid_path(run_id, repo_root, pidfile_step).unlink()
                except OSError:
                    pass

    if run_id and repo_root is not None and stop_requested(run_id, repo_root):
        return False, f"{step} agent stopped by operator request"
    # Judge only the final result event, as with `--output-format json`: tool
    # output elsewhere in the stream must not trip the failure markers.
    proc_returncode, proc_stdout, proc_stderr = proc.returncode, _result_line(stdout), stderr or ""
    _usage = usage_from_envelope(proc_stdout)
    if _usage:
        report_usage(**_usage)
    return judge_agent_result(proc_returncode, proc_stdout, proc_stderr)


def _default_merge_check(run: "DispatchRun", issue: int, cwd) -> Optional[bool]:
    from services.sprint_manager.ticket_verify import issue_merged_on_branch

    return issue_merged_on_branch(issue, run.sprint_branch, cwd)


def _demote_unmerged(run: "DispatchRun", issue: int) -> None:
    """Move a ticket off UAT back to SIT and say why (#2963)."""
    from services.sprint_manager.ticket_verify import UNMERGED_DETAIL

    try:
        from services.sprint_manager.state_machine import TicketState, transition

        transition(issue, TicketState.SIT, actor="dispatch_runner", repo=run.repo)
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).warning("could not move #%s to SIT: %s", issue, exc)
    try:
        import github_client

        github_client.add_comment(
            issue,
            f"⚠️ {UNMERGED_DETAIL} `{run.sprint_branch}`. The merge was refused or "
            f"never pushed, so the label was moved back to SIT.",
            repo_name=run.repo,
        )
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).warning("could not comment on #%s: %s", issue, exc)


def _check_tester_merge(run: "DispatchRun", issue: int, cwd, merge_check=None) -> tuple[bool, str]:
    """After a passing tester step, confirm the merge is on the sprint branch."""
    from services.sprint_manager.ticket_verify import UNMERGED_DETAIL

    if not run.sprint_branch:
        return True, ""
    merged = (merge_check or _default_merge_check)(run, issue, cwd)
    if merged is False:
        _demote_unmerged(run, issue)
        return False, UNMERGED_DETAIL
    return True, ""


def _unmerged_ticket_commits(run: "DispatchRun", cwd) -> list[int]:
    """Failed/skipped tickets whose code is on the sprint branch (#2963 AC3)."""
    from services.sprint_manager.ticket_verify import failed_ticket_commits

    passed = {o.issue for o in run.outcomes if o.step == "tester" and o.ok}
    failed = [t for t in run.tickets if t not in passed]
    return failed_ticket_commits(run.sprint_branch, run.started_at, failed, cwd)


def _default_verify(*, step: str, issue: int, repo, report: str) -> tuple[bool, str]:
    """Real ticket verification against GitHub (issue #2328).

    Kept as a module-level default so tests can inject a stub, and so a caller
    can pass ``verify=None`` to skip verification entirely (e.g. dry runs).
    """
    from services.sprint_manager.ticket_verify import verify_step

    def _labels(issue_num: int, repo_name):
        import github_client

        data = github_client.get_issue_live(issue_num, repo_name=repo_name)
        return [lbl["name"] for lbl in data.get("labels", [])]

    def _open_pr(issue_num: int, repo_name):
        """Number of an open PR whose branch belongs to this issue, if any."""
        import subprocess

        try:
            out = subprocess.run(
                ["gh", "pr", "list", "--repo", repo_name or "", "--state", "open",
                 "--json", "number,headRefName"],
                capture_output=True, text=True, timeout=60,
            )
            if out.returncode != 0:
                return None
            for pr in json.loads(out.stdout or "[]"):
                head = str(pr.get("headRefName", ""))
                if head.startswith(f"feature/{issue_num}-") or f"-{issue_num}" == head[-len(str(issue_num)) - 1:]:
                    return pr.get("number")
        except Exception:
            return None
        return None

    def _apply(issue_num: int, step_name: str, repo_name):
        from services.sprint_manager.state_machine import TicketState, transition

        target = TicketState.SIT if step_name == "coder" else TicketState.UAT
        if target is TicketState.UAT:
            # Never force UAT for a merge finish_feature refused (#2963 AC2).
            run = getattr(_CURRENT, "run", None)
            if run is not None and run.sprint_branch and \
                    _default_merge_check(run, issue_num, getattr(_CURRENT, "repo_root", None) or ".") is False:
                raise RuntimeError("merge not on sprint branch; label stays SIT")
        transition(issue_num, target, actor="dispatch_runner", repo=repo_name)

    return verify_step(
        step=step, issue=issue, repo=repo, report=report,
        fetch_labels=_labels, fetch_open_pr=_open_pr, apply_label=_apply,
    )


def _gate_sprint_pr(
    *, sprint_branch: str, target: str = "develop", repo: str, cwd: Path,
    python: Optional[str] = None, run_id: Optional[str] = None, **kw
) -> tuple[bool, str]:
    """Baseline-delta check for the sprint → develop PR (AC #2316 + #2329).

    Runs the suite on the sprint branch in `cwd` and compares against the
    recorded develop baseline.  Returns (allowed, reason).  Called by
    _open_sprint_pr before `gh pr create` so neither merge type bypasses the
    gate (per AC4: "the baseline-delta check runs … against develop for the
    final sprint merge").

    Kill-switch: COMMANDER_BASELINE_CHECK=0 skips and returns True.
    """
    from services.sprint_manager.commander_paths import discover_commander_dir
    from services.sprint_manager.merge_baseline import (
        MergeCheck,
        check_against_baseline,
        collection_failed,
        load_baseline,
        parse_errored_test_ids,
        parse_failed_test_ids,
    )
    from services.sprint_manager.suite_health_gate import _parse_pytest_output

    if os.environ.get("COMMANDER_BASELINE_CHECK", "1") == "0":
        return True, "Baseline-delta check disabled (COMMANDER_BASELINE_CHECK=0)"

    try:
        commander_dir = discover_commander_dir(cwd)
    except Exception as exc:
        return False, f"could not locate .commander dir from {cwd}: {exc}"

    baseline = load_baseline(repo or "", commander_dir)
    if baseline is None:
        # #3083: an unmeasured project is still not a safe one (#2316), but
        # failing the sprint on it blamed every run for old failures. Measure
        # develop first and compare against that. If it cannot be measured the
        # gate still refuses — a branch never sets its own baseline.
        from services.sprint_manager.baseline_recorder import record_baseline_from_ref
        from services.sprint_manager.merge_baseline import (
            MANUAL_RECORD_HINT,
            auto_record_enabled,
        )

        if not auto_record_enabled():
            return False, (
                f"no baseline recorded for {repo} and automatic recording is off "
                f"(COMMANDER_BASELINE_AUTO_RECORD=0); "
                + MANUAL_RECORD_HINT.format(repo=repo)
            )
        baseline, rec_msg = record_baseline_from_ref(
            repo=repo or "", cwd=cwd, commander_dir=commander_dir,
            ref=target, python=python,
        )
        if baseline is None:
            return False, (
                f"no baseline recorded for {repo} and recording one from "
                f"{target} failed: {rec_msg}"
            )

    # shlex, not str.split: since #2339 a recorded baseline carries
    # `tests/ -q -m "not live_http"`, and str.split would hand pytest the
    # three fragments `-m`, `"not`, `live_http"` — a broken -m expression that
    # aborts the run, which this gate would then report as a refusal.
    pytest_args = shlex.split(baseline.pytest_args or 'tests/ -q -m "not live_http"')
    # Same default as finish_feature.py. The suite measures 741.96s on this
    # repo, so 900 sat close enough to the edge that a slow run would time out
    # and read as a refusal.
    timeout = int(os.environ.get("COMMANDER_BASELINE_TIMEOUT", "1800"))

    # Process-group kill on timeout so nested pytest grandchildren cannot
    # survive as PPID-1 orphans (issue #2345).
    from services.sprint_manager.pytest_runner import run_pytest

    # Measure origin/<sprint_branch> in a throwaway worktree. The coder
    # worktree may sit on a stale feature branch (the tester merges and pushes
    # from its own clone), so running in ``cwd`` would test the wrong code.
    import shutil
    import tempfile

    import datetime as _dt

    if run_id:
        log_path = commander_dir / "logs" / "dispatch" / run_id / "sprint-pr-gate.log"
    else:
        stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        log_path = commander_dir / "logs" / (
            f"sprint-pr-gate-{sprint_branch.replace('/', '-')}-{stamp}.log"
        )

    def _write_log(text: str, attempt: int) -> None:
        # Written before the worktree is removed so the evidence outlives it.
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "a" if attempt > 1 else "w", encoding="utf-8") as fh:
                if attempt > 1:
                    fh.write(f"\n\n===== attempt {attempt} =====\n")
                fh.write(text)
        except Exception:  # noqa: BLE001
            pass

    def _measure(attempt: int, extra_args: Optional[list] = None):
        """One pytest run in a fresh worktree -> (rc, output, error_msg)."""
        tmpdir = tempfile.mkdtemp(prefix="commander-sprintpr-")
        wt = str(Path(tmpdir) / "wt")
        try:
            subprocess.run(
                ["git", "fetch", "origin", sprint_branch],
                cwd=str(cwd), capture_output=True, text=True, timeout=120,
            )
            add = subprocess.run(
                ["git", "worktree", "add", "--detach", wt, f"origin/{sprint_branch}"],
                cwd=str(cwd), capture_output=True, text=True, timeout=120,
            )
            if add.returncode != 0:
                return None, "", (
                    f"could not create worktree for origin/{sprint_branch}: "
                    f"{(add.stderr or add.stdout).strip()[:300]}"
                )
            try:
                py_kw = {"python": python} if python else {}
                result = run_pytest(extra_args or pytest_args, cwd=wt, timeout=timeout, **py_kw)
                out = (result.stdout or "") + (result.stderr or "")
                rc = result.returncode
                _write_log(f"# pytest rc={rc}\n{out}", attempt)
                return rc, out, None
            except subprocess.TimeoutExpired:
                return None, "", f"baseline-delta check timed out after {timeout}s on {sprint_branch}"
            except Exception as exc:
                return None, "", f"baseline-delta check could not run: {exc}"
        finally:
            try:
                subprocess.run(
                    ["git", "worktree", "remove", "--force", wt],
                    cwd=str(cwd), capture_output=True, text=True, timeout=60,
                )
            except Exception:  # noqa: BLE001
                pass
            shutil.rmtree(tmpdir, ignore_errors=True)

    rc, output, err = _measure(1)
    if err:
        return False, err
    _c = _parse_pytest_output(output)
    if _c.passed + _c.failed == 0:
        # An empty run (killed, OOM, INTERNALERROR) must not read as 0/0 green.
        # Retry once in a fresh worktree before refusing.
        rc, output, err = _measure(2)
        if err:
            return False, err
        _c = _parse_pytest_output(output)
        if _c.passed + _c.failed == 0:
            return False, (
                f"the suite executed no tests on {sprint_branch} "
                f"(0 passed, 0 failed) after one retry; pytest rc={rc} "
                f"(negative = killed by signal {abs(rc) if rc is not None and rc < 0 else 'N'}); "
                f"last 1500 chars of output: {output[-1500:]!r}; "
                f"gate log: {log_path}"
            )
    if rc is not None and rc < 0:
        return False, (
            f"pytest was killed by signal {abs(rc)} (rc={rc}) on {sprint_branch} "
            f"after a partial summary; result is not trustworthy; "
            f"last 1500 chars of output: {output[-1500:]!r}; gate log: {log_path}"
        )

    failed_ids = parse_failed_test_ids(output)
    error_ids = parse_errored_test_ids(output)
    # Use the shared parser. A local `re.search(r"(\d+) failed", output)` takes
    # the FIRST match anywhere in the blob, and commander's suite runs pytest as
    # a subprocess in places, so their captured output carries counts of their
    # own. That exact inline form reported passed=5 failed=999 for a run that was
    # 7279/2377 (issue #2331); _parse_pytest_output reads the last real summary
    # line instead. The command run here is `pytest tests/ -q` — precisely the
    # invocation that misparsed.
    _counts = _parse_pytest_output(output)
    passed_now, failed_now, errored_now = (
        _counts.passed, _counts.failed, _counts.errors
    )

    check = check_against_baseline(
        failed_now=failed_now,
        failing_test_ids_now=failed_ids,
        baseline=baseline,
        passed_now=passed_now,
        collection_error=collection_failed(output),
        errored_now=errored_now,
        erroring_test_ids_now=error_ids,
    )
    # #3083: fail only for tests that pass on the baseline commit and fail on
    # the sprint branch, after one re-run of those tests. A baseline that holds
    # ids decides on ids alone; the raw count is not a verdict (it rises when a
    # flaky baseline test happens to fail).
    if not check.allowed and passed_now + failed_now > 0 and (
        baseline.failed_test_ids or not baseline.failed
    ):
        from services.sprint_manager.merge_baseline import (
            MAX_RETRY_IDS,
            flaky_ids_after_rerun,
            new_failure_candidates,
        )

        base_fail = set(baseline.failed_test_ids or [])
        cands = sorted(set(failed_ids) - base_fail)
        if baseline.errored_test_ids is not None:
            new_err = sorted(set(error_ids) - set(baseline.errored_test_ids))
        else:
            new_err = []
        if cands and len(cands) <= MAX_RETRY_IDS:
            _rc2, out2, err2 = _measure(3, ["-q", "-p", "no:cacheprovider", *cands])
            if not err2:
                flaky = set(flaky_ids_after_rerun(cands, out2))
                cands = [c for c in cands if c not in flaky]
        if not cands and not new_err:
            return True, (
                f"no new failures against baseline {baseline.recorded_from_sha[:8] or baseline.recorded_from_ref}: "
                f"{failed_now} failing, all already failing or flaky"
            )
        check = MergeCheck(
            allowed=False,
            reason=f"{len(cands) + len(new_err)} test(s) pass on the baseline and fail on {sprint_branch}",
            new_failing_tests=cands, new_erroring_tests=new_err,
            failed_now=failed_now, failed_baseline=baseline.failed,
            errored_now=errored_now, errored_baseline=baseline.errored or 0,
        )

    summary = check.summary()
    return check.allowed, f"{summary} (gate log: {log_path})" if not check.allowed else summary


def _full_suite_failed_tests(gate_error: str) -> list[str]:
    """Test ids the gate named as new failures/errors (#3083)."""
    text = gate_error or ""
    out: list[str] = []
    for marker in ("not failing in the baseline:", "not erroring in the baseline:"):
        if marker in text:
            chunk = text.split(marker, 1)[1].split("\n\n", 1)[0]
            out += re.findall(r"^\s+- (\S+)", chunk, re.M)
    return out


def _full_suite_failure(gate_error: str) -> dict:
    """Sprint-level failure record for a refused full-suite gate (#2994)."""
    text = gate_error or ""
    new = re.findall(r"^\s+- \S+", text.split("not failing in the baseline:", 1)[-1], re.M) \
        if "not failing in the baseline:" in text else []
    n = len(new)
    if not n:
        m = re.search(r"Failing now: (\d+)\. Baseline: (\d+)", text)
        n = max(int(m.group(1)) - int(m.group(2)), 0) if m else 0
    log = re.search(r"gate log: (\S+?)\)?\s*$", text)
    return {"step": "full_suite", "message": f"Full suite: {n} new failures",
            "log_path": log.group(1) if log else None}


def _open_sprint_pr(
    run: DispatchRun, *, cwd: Path, python: Optional[str] = None
) -> Optional[int]:
    """Open a PR from sprint/sprint-N into develop (issue #2329).

    Runs the baseline-delta check (_gate_sprint_pr) against develop first so
    that neither merge type bypasses AC #2316 (AC4 of #2329).  Returns the PR
    number on success, None when the gate refuses or on any other failure.
    Failures are non-fatal: the sprint is done and the tickets have merged;
    only the sprint PR is missing.
    """
    branch = run.sprint_branch
    repo = run.repo
    if not branch or not repo:
        return None

    gate_ok, gate_msg = _gate_sprint_pr(
        sprint_branch=branch, target="develop", repo=repo, cwd=cwd, python=python,
        run_id=getattr(run, "run_id", None),
    )
    if not gate_ok:
        run.sprint_pr_error = f"baseline gate refused: {gate_msg}"
        return None

    # Re-dispatch after a rerun: the PR may already exist; reuse it.
    try:
        existing = subprocess.run(
            ["gh", "pr", "list", "--repo", repo, "--head", branch,
             "--base", "develop", "--state", "open",
             "--json", "number", "--jq", ".[0].number"],
            capture_output=True, text=True, cwd=str(cwd), timeout=60,
        )
        if existing.returncode == 0 and existing.stdout.strip().isdigit():
            return int(existing.stdout.strip())
    except Exception:  # noqa: BLE001
        pass

    try:
        label = run.sprint_label
        result = subprocess.run(
            [
                "gh", "pr", "create",
                "--repo", repo,
                "--head", branch,
                "--base", "develop",
                "--title", f"Sprint {label} → develop",
                "--body", (
                    f"Merges all tickets from **{label}** into develop.\n\n"
                    f"Sprint branch: `{branch}`\n"
                    f"Dispatch run: `{run.run_id}`\n\n"
                    f"Review and merge when ready to bring the sprint into develop."
                ),
            ],
            capture_output=True, text=True, cwd=str(cwd), timeout=60,
        )
        if result.returncode == 0:
            # gh pr create prints the PR URL; extract the number from the tail.
            url = result.stdout.strip().splitlines()[-1].strip()
            m = __import__("re").search(r"/pull/(\d+)$", url)
            if m:
                return int(m.group(1))
            run.sprint_pr_error = f"could not parse PR url: {url!r}"
            return None
        run.sprint_pr_error = (
            f"gh pr create failed: {(result.stderr or result.stdout).strip()[:300]}"
        )
    except Exception as exc:  # noqa: BLE001
        run.sprint_pr_error = f"gh pr create raised: {exc}"
    return None


def _env_flag_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def _wrapup_skipped(step: str) -> bool:
    """Escape hatches from issue #2343 AC5."""
    if step == "reviewer":
        return _env_flag_truthy("COMMANDER_SKIP_REVIEW")
    if step == "documentor":
        return _env_flag_truthy("COMMANDER_SKIP_DOCS")
    return False


def _reviewer_result_path(run: "DispatchRun", repo_root: Path) -> Path:
    return dispatch_log_path(run.run_id, 0, "reviewer", repo_root).with_name(
        REVIEW_RESULT_FILENAME)


def _settle_reviewer(run, detail, spawn, step_cwd, config, baseline_note,
                     spawn_kwargs, repo_root) -> bool:
    """Read the reviewer's structured result and decide whether the sprint goes on (#3082).

    1. Result file / JSON block. 2. If absent or invalid, ask once more for only
    the result. 3. Still absent: a posted review comment lets the sprint continue
    with a warning; no comment fails the step. Blockers above 0, or a review that
    says the sprint is not complete, stop the merge.
    """
    result_file = _reviewer_result_path(run, repo_root)
    texts = [detail]
    result = parse_reviewer_result(detail, result_file)
    if (result is None and parse_reviewer_line(detail) is None
            and not reviewer_says_not_complete(detail)):
        retry_ok, retry_detail = spawn(
            "reviewer", 0, run.repo,
            cwd=step_cwd, baseline_note=baseline_note,
            prompt=build_reviewer_result_retry_prompt(run, result_file),
            model=_wrapup_model("reviewer", config), **spawn_kwargs)
        if retry_ok:
            texts.append(retry_detail)
            result = parse_reviewer_result(retry_detail, result_file)
    outcome = run.outcomes[-1]
    run.reviewer_follow_ups = parse_follow_up_tickets("\n".join(texts))
    if result is not None:
        run.reviewer_findings = {k: v for k, v in result.items() if k != "follow_up_tickets"}
        if result.get("follow_up_tickets"):
            run.reviewer_follow_ups = result["follow_up_tickets"]
        if result["blockers"] > 0:
            outcome.ok = False
            outcome.detail = f"reviewer found {result['blockers']} blockers"
            return False
        if not result["complete"]:
            outcome.ok = False
            outcome.detail = "reviewer says the sprint is not complete"
            return False
        return True
    # No structured result. A prose "not complete" still stops the merge.
    if any(reviewer_says_not_complete(t) for t in texts):
        run.reviewer_findings = None
        outcome.ok = False
        outcome.detail = "reviewer says the sprint is not complete"
        return False
    legacy = parse_reviewer_line("\n".join(texts))
    if legacy is not None:
        run.reviewer_findings = legacy
        if legacy["blockers"] > 0:
            outcome.ok = False
            outcome.detail = f"reviewer found {legacy['blockers']} blockers"
            return False
        return True
    run.reviewer_findings = None
    if review_comment_exists(run):
        run.reviewer_warning = REVIEW_POSTED_WARNING
        outcome.detail = f"warning: {REVIEW_POSTED_WARNING}"
        return True
    if _review_soft_fail():
        run.reviewer_warning = NO_FINDINGS_DETAIL
        outcome.detail = f"warning: {NO_FINDINGS_DETAIL}"
        return True
    outcome.ok = False
    outcome.detail = NO_FINDINGS_DETAIL
    return False


def build_wrapup_prompt(step: str, run: DispatchRun, refs: Optional[dict] = None) -> str:
    """Prompt for a once-per-sprint wrap-up agent (reviewer / documentor)."""
    branch = run.sprint_branch or "(no sprint branch)"
    tickets = ", ".join(f"#{n}" for n in run.tickets) or "(none)"
    if step == "reviewer":
        refs = refs if refs is not None else reviewer_refs(run)
        inputs = "".join(
            f"{k}={refs.get(k) or '(unavailable)'}\n"
            for k in ("REPO", "SPRINT_LABEL", "SPRINT_SUMMARY_ISSUE",
                      "SPRINT_BRANCH", "BASE_REF", "HEAD_REF", "REVIEW_RESULT_FILE"))
        return (
            f"You are the sprint reviewer for {run.repo} / {run.sprint_label}.\n"
            f"Sprint branch: {branch}\n"
            f"Tickets in this dispatch (order preserved): {tickets}\n\n"
            f"Inputs (also in your environment):\n{inputs}\n"
            "Run the `reviewer` agent workflow against `BASE_REF..HEAD_REF` using "
            "remote refs only (never the working tree): review the merged ticket "
            "diffs vs their specs, post one structured review comment on "
            "SPRINT_SUMMARY_ISSUE, open follow-up tickets for non-blockers, then "
            "exit. Never ask for input — if an input is missing, still review and "
            "report the reason in the result. Report your result as JSON in the file "
            "named by REVIEW_RESULT_FILE (also print it as a ```json block) with keys "
            "complete, blockers, suggestions, nits, follow_ups, design_gaps. "
            "Do not open the sprint→develop PR — dispatch owns that.\n"
            "UAT_BASE_URL, UAT_DEPLOYED_SHA and AGENT_BROWSER are set in your "
            "environment for the visual gap review (Step 2.5); when AGENT_BROWSER "
            "is 0 or UAT is behind the sprint, record SKIP with the reason.\n"
        )
    if step == "documentor":
        return (
            f"You are the sprint documentor for {run.repo} / {run.sprint_label}.\n"
            f"Sprint branch: {branch}\n"
            f"Tickets in this dispatch (order preserved): {tickets}\n\n"
            "Run the documenter agent against the sprint branch: update README / "
            "CHANGELOG / architecture docs for what shipped, commit on the sprint "
            "branch so the docs ride in the same sprint→develop PR. Do not open "
            "that PR — dispatch owns that.\n"
        )
    raise ValueError(f"unknown wrap-up step: {step!r}")


def _wrapup_model(step: str, config: Optional[ProjectDispatchConfig]) -> str:
    if config is not None:
        configured = config.model_for(step)
        if configured:
            return configured
    if step == "reviewer":
        return DEFAULT_REVIEWER_MODEL
    if step == "documentor":
        return DEFAULT_DOCUMENTOR_MODEL
    return DEFAULT_MODEL


def _skip_coder_for_step_retry(run: "DispatchRun", issue: int, verify) -> bool:
    """True when a child-sprint ticket is already at SIT (step-mode retry, #2489).

    The coder's branch is kept and only the tester reruns. Limited to child
    labels and real (verifying) runs so ordinary dispatches never hit GitHub here.
    """
    if verify is None or "." not in run.sprint_label:
        return False
    try:
        import github_client  # noqa: PLC0415
        iss = github_client.get_issue_live(issue, repo_name=run.repo)
        return "SIT" in {l.get("name") for l in iss.get("labels", [])}
    except Exception:
        return False


def execute_run(run: "DispatchRun", **kwargs) -> "DispatchRun":
    """Crash-safe wrapper: an unexpected exception marks the run failed
    instead of leaving it ``running`` forever."""
    repo_root = kwargs["repo_root"]
    _CURRENT.run_id = run.run_id
    _CURRENT.repo_root = repo_root
    _CURRENT.run = run
    summary_on = kwargs.pop("summary_issues", None)
    if summary_on is None:
        # Auto: only when the real spawner is in use, so tests that inject a
        # fake spawn never reach GitHub unless they opt in (#2958).
        summary_on = kwargs.get("spawn") is None
    try:
        if summary_on:
            from services.sprint_manager import dispatch_summary  # noqa: PLC0415
            dispatch_summary.ensure_summary_issue(run, repo_root)
        out = _execute_run_inner(run, **kwargs)
        if summary_on and out.status in ("done", "failed", "stopped"):
            from services.sprint_manager import dispatch_summary  # noqa: PLC0415
            dispatch_summary.update_summary_issue(out, repo_root)
        # Terminal run: a leftover flag would only be litter (#2415).
        if out.status in ("stopped", "done", "failed", "paused"):
            clear_stop_flag(run.run_id, repo_root)
        if out.status in ("stopped", "done", "failed"):
            _clear_flag(pause_flag_path(run.run_id, repo_root))
        if out.status != "running":
            _clear_flag(skip_flag_path(run.run_id, repo_root))
        return out
    except Exception as exc:  # noqa: BLE001
        run.status = "failed"
        run.current_issue = None
        run.current_step = None
        run.finished_at = _now()
        try:
            run.error = f"runner crashed: {type(exc).__name__}: {exc}"
        except Exception:  # noqa: BLE001
            pass
        save_run(run, repo_root)
        clear_stop_flag(run.run_id, repo_root)
        if summary_on:
            try:
                from services.sprint_manager import dispatch_summary  # noqa: PLC0415
                dispatch_summary.update_summary_issue(run, repo_root)
            except Exception:  # noqa: BLE001
                pass
        return run
    finally:
        _CURRENT.run_id = None
        _CURRENT.repo_root = None
        _CURRENT.run = None


def _is_agent_process(pid: int) -> bool:
    """True when *pid* is alive, leads its own group and looks like our agent CLI."""
    try:
        if os.getpgid(pid) != pid:
            return False
        out = subprocess.run(
            ["ps", "-p", str(pid), "-o", "command="],
            capture_output=True, text=True, timeout=5, check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    from services.sprint_manager.agent_cli import claude_bin
    return Path(claude_bin()).name in out


def mark_stale_runs_interrupted(repo_root: Path) -> int:
    """Startup sweep: runs left ``running``/``queued`` by a dead process are
    marked ``interrupted``. Returns the number of runs changed."""
    n = 0
    d = runtime_dir(repo_root)
    if not d.exists():
        return 0
    for f in d.glob("dispatch-*.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if data.get("status") in ("running", "queued"):
            data["status"] = "interrupted"
            data["stop_reason"] = "server_restart"
            data["finished_at"] = _now()
            data["restart_pending_resume"] = True
            # An agent the dead server spawned may still be running: terminate
            # it when it verifiably is ours, otherwise just record the pid.
            pid = None
            rid0 = f.name[len("dispatch-"):-len(".json")]
            for pidf in [f.with_suffix(".pid")] + [pid_path(rid0, repo_root, st) for st in STEPS]:
                try:
                    pid = int(pidf.read_text().strip())
                except (OSError, ValueError):
                    continue
                if not _is_agent_process(pid):
                    continue
                _kill_group(pid)
                data["orphan_agent_pid"] = pid
                data["orphan_agent_action"] = "terminated"
            if pid and "orphan_agent_action" not in data:
                data["orphan_agent_pid"] = pid
                data["orphan_agent_action"] = "not_running"
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            os.replace(tmp, f)
            n += 1
            try:  # phone notification: restart interrupted a run
                import db as _db  # noqa: PLC0415
                _db.record_dispatch_event(
                    "run_interrupted", project=data.get("repo"), run_id=rid0,
                    payload={"sprint": data.get("sprint_label")})
            except Exception:  # noqa: BLE001
                pass
    # Overnight / queue records left active by the dead process (#2696).
    for pat, active in (("overnight-*.json", ("queued", "dispatching", "retrying")),
                        ("queue-*.json", ("queued", "running", "dispatching", "retrying"))):
        for f in d.glob(pat):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if isinstance(data, dict) and data.get("status") in active:
                data["status"] = "interrupted"
                data["stop_reason"] = "server_restart"
                data["finished_at"] = _now()
                tmp = f.with_suffix(".tmp")
                tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
                os.replace(tmp, f)
                n += 1
    # Pid files and stop flags that no live run owns are litter.
    for pat in ("dispatch-*.pid", "dispatch-*.stop"):
        for f in d.glob(pat):
            rid = f.name[len("dispatch-"):-len(f.suffix)]
            for st in STEPS:  # pipelined per-step pid files (#2510)
                if rid.endswith("-" + st):
                    rid = rid[:-len(st) - 1]
            rj = d / f"dispatch-{rid}.json"
            try:
                status = json.loads(rj.read_text(encoding="utf-8")).get("status")
            except Exception:  # noqa: BLE001
                status = None
            if status not in ("running", "queued"):
                try:
                    f.unlink()
                except OSError:
                    pass
    return n


RESUME_WINDOW_S = 30 * 60


def resume_on_restart_enabled() -> bool:
    """Setting COMMANDER_RESUME_ON_RESTART; on unless set to 0/false/no/off (#3089).

    Default is on (PRD). Set it to 0 in the environment of a clone that must not resume.
    """
    return os.environ.get("COMMANDER_RESUME_ON_RESTART", "1").strip().lower() not in (
        "0", "false", "no", "off")


def _age_s(iso: Optional[str]) -> float:
    try:
        t = datetime.fromisoformat(str(iso))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - t).total_seconds()
    except (TypeError, ValueError):
        return float("inf")


def resume_interrupted_runs(repo_root: Path, **start_kwargs) -> list[str]:
    """Resume under an exclusive lock on the runtime folder (#3094).

    Dashboards sharing one runtime folder serialise here; the pass re-reads the
    run files once it holds the lock, so a run the other dashboard already
    resumed (``resumed_by`` / cleared ``restart_pending_resume``) is skipped.
    """
    d = runtime_dir(repo_root)
    if not d.exists():
        return []
    import fcntl  # noqa: PLC0415
    with open(d / ".resume.lock", "a+") as lockf:
        fcntl.flock(lockf, fcntl.LOCK_EX)
        try:
            return _resume_interrupted_runs_locked(repo_root, **start_kwargs)
        finally:
            fcntl.flock(lockf, fcntl.LOCK_UN)


def _resume_interrupted_runs_locked(repo_root: Path, **start_kwargs) -> list[str]:
    """Continue runs the startup sweep just interrupted (#3089). Returns new run ids.

    Each interrupted run resumes at most once (``resumed_by``). A run that is
    itself a resume interrupted again within 30 minutes is not resumed: the
    ``run_interrupted`` event already notifies. A sprint with an active run, or
    one already resumed in this pass, is never dispatched a second time.
    """
    d = runtime_dir(repo_root)
    if not d.exists():
        return []
    enabled = resume_on_restart_enabled()
    pending = []
    for f in d.glob("dispatch-*.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if data.get("status") == "interrupted" and data.get("restart_pending_resume"):
            pending.append((str(data.get("finished_at") or ""), f, data))
    started: list[str] = []
    seen: set = set()
    for _fin, f, data in sorted(pending, key=lambda x: x[0], reverse=True):
        key = (data.get("repo"), data.get("sprint_label"))
        data["restart_pending_resume"] = False  # one attempt per interruption
        reason = None
        if not enabled:
            reason = "disabled"
        elif data.get("resumed_by"):
            reason = "already_resumed"
        elif data.get("resumed_from") and _age_s(data.get("resumed_at")) < RESUME_WINDOW_S:
            reason = "second_restart_within_30m"
        elif key in seen or list_dispatch_runs(
                repo_root, sprint_label=key[1], repo=key[0]):
            reason = "sprint_already_active"
        run_obj = None
        if reason is None:
            seen.add(key)
            try:
                run_obj = DispatchRun(
                    run_id="", sprint_label=data["sprint_label"],
                    tickets=list(data.get("tickets") or []),
                    outcomes=[StepOutcome(o["issue"], o["step"], bool(o["ok"]))
                              for o in data.get("outcomes") or []],
                    skipped=list(data.get("skipped") or []))
                todo = run_obj.remaining()
                cwd = Path(data.get("cwd") or repo_root)
                if not todo:
                    reason = "nothing_remaining"
                else:
                    cfg = load_project_config(cwd)
                    rid0 = f.name[len("dispatch-"):-len(".json")]
                    new = start_run(
                        data["sprint_label"], todo, repo=data.get("repo"),
                        repo_root=repo_root, cwd=cwd, config=cfg,
                        sprint_branch=data.get("sprint_branch"),
                        started_by=data.get("started_by"),
                        pipeline=bool(data.get("pipeline")),
                        stop_on_failure=bool(data.get("stop_on_failure")),
                        resumed_from=rid0, **start_kwargs)
                    data["resumed_by"] = new.run_id
                    started.append(new.run_id)
                    _emit(new, "run_resumed", resumed_from=rid0)
            except Exception as exc:  # noqa: BLE001
                reason = f"resume_failed: {type(exc).__name__}: {exc}"
        if reason:
            data["resume_skipped"] = reason
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, f)
    return started


def _emit(run: "DispatchRun", type: str, *, ticket: Optional[int] = None,
          step: Optional[str] = None, **payload) -> None:
    """Append a dispatch event (issue #2701). Call after the state is saved.

    Never raises: the events feed must not be able to fail a run.
    """
    try:
        import db as _db  # noqa: PLC0415
        payload.setdefault("sprint", run.sprint_label)
        _db.record_dispatch_event(
            type, project=run.repo, run_id=run.run_id,
            ticket=ticket, step=step, payload=payload)
    except Exception:  # noqa: BLE001
        pass


def _apply_stall_reason(run: "DispatchRun") -> None:
    """Persist stalled/crashed as the run's stop_reason (A2 mechanism, #2702)."""
    reason = getattr(_CURRENT, "stop_reason", None)
    if reason:
        run.stop_reason = reason
        _CURRENT.stop_reason = None


def _emit_stalled(run: "DispatchRun", ticket, step) -> None:
    """Emit run_stopped with the stop_reason when a stall/crash ended the run.
    ``_emit`` is a no-op-on-failure, so a missing events feed is harmless."""
    if run.stop_reason in (_stall.STALLED, _stall.CRASHED):
        _emit(run, "run_stopped", ticket=ticket, step=step,
              stop_reason=run.stop_reason)


def _stopped(run: "DispatchRun", repo_root: Path, issue=None, step=None) -> "DispatchRun":
    """Commit the stopped state, then emit run_stopped."""
    run.status = "stopped"
    run.current_issue = None
    run.current_step = None
    run.finished_at = _now()
    save_run(run, repo_root)
    _emit(run, "run_stopped", ticket=issue, step=step)
    return run


_log = logging.getLogger(__name__)

_ISSUE_DEP_RE = re.compile(r"depends\s+on\s*:?\s*([^\n]*)", re.IGNORECASE)


def parse_dependencies(body: str) -> list[int]:
    """Issue numbers named on ``Depends on: #M[, #K]`` lines of a ticket body."""
    out: list[int] = []
    for m in _ISSUE_DEP_RE.finditer(body or ""):
        for n in re.findall(r"#(\d+)", m.group(1)):
            if int(n) not in out:
                out.append(int(n))
    return out


def _default_deps(run: "DispatchRun") -> Callable[[int], list[int]]:
    """Live ``Depends on:`` lookup. Raises when the fetch fails: callers treat
    that as *unknown* dependencies (``dependency_unknown``), never as none (#2955)."""
    def _fn(issue: int) -> list[int]:
        import github_client  # noqa: PLC0415
        iss = github_client.get_issue_live(issue, repo_name=run.repo)
        return parse_dependencies(iss.get("body") or "")
    return _fn


def _safe_deps(deps_fn: Callable[[int], list[int]], issue: int) -> Optional[list[int]]:
    """Dependencies of ``issue``, or None when they could not be determined."""
    try:
        return list(deps_fn(issue))
    except Exception:  # noqa: BLE001
        return None


def order_by_dependencies(tickets: list[int], deps: dict[int, list[int]]) -> list[int]:
    """Stable topological order: in-run dependencies first, caller order otherwise.

    Dependencies outside ``tickets`` are ignored. On a cycle the remaining
    tickets keep their caller order (the runner then waits on nothing it cannot
    satisfy because cyclic members are emitted anyway).
    """
    in_run = set(tickets)
    done: list[int] = []
    placed: set[int] = set()
    visiting: set[int] = set()

    def visit(t: int) -> None:
        if t in placed or t in visiting:
            return
        visiting.add(t)
        for d in deps.get(t) or []:
            if d in in_run and d != t:
                visit(d)
        visiting.discard(t)
        if t not in placed:
            placed.add(t)
            done.append(t)

    for t in tickets:
        visit(t)
    return done


def _reorder_for_dependencies(run, deps_fn, verify, repo_root) -> None:
    """Reorder ``run.tickets`` so dependencies run first; warn in the run log."""
    if len(run.tickets) < 2:
        return
    fn = deps_fn or (_default_deps(run) if verify is not None else (lambda _i: []))
    deps = {t: (_safe_deps(fn, t) or []) for t in run.tickets}
    new = order_by_dependencies(list(run.tickets), deps)
    if new != list(run.tickets):
        _log.warning("dispatch %s: reordered tickets %s -> %s to honour Depends on",
                     run.run_id, run.tickets, new)
        run.tickets = new
        save_run(run, repo_root)
        _emit(run, "tickets_reordered", tickets=list(new),
              reason="depends_on")


def _max_agents() -> int:
    """Interim concurrency cap for a pipelined run (``COMMANDER_MAX_AGENTS``)."""
    try:
        return max(1, int(os.environ.get("COMMANDER_MAX_AGENTS", "").strip()))
    except ValueError:
        return 2


_PIPELINE_TESTER_NOTE = (
    "PIPELINED RUN: the sprint branch may have advanced since this feature branch was "
    "cut (another ticket was merged while the coder worked). Before merging, merge the "
    "latest origin sprint branch into the feature branch, resolve any conflicts, rerun "
    "the tests, and state in your report whether a conflict occurred and how it was "
    "resolved. Never swallow a conflict silently."
)


def _run_pipelined(
    run: "DispatchRun", *, repo_root: Path, cwd: Path, baseline_note: str,
    spawn, config, verify, deps_fn, merge_check=None,
) -> Optional["DispatchRun"]:
    """Per-ticket loop with one coder and one tester in flight (#2510).

    Returns the run when it ended early (failed / stopped / paused), or None
    when every ticket passed and the wrap-up should continue.
    """
    cond = threading.Condition()
    deps_fn = deps_fn or (_default_deps(run) if verify is not None else (lambda _i: []))
    todo = [t for t in run.tickets if t not in run.skipped]
    order = {t: i for i, t in enumerate(run.tickets)}
    sem = threading.BoundedSemaphore(_max_agents())
    st = {
        "queue": [],          # tickets awaiting the tester, in dispatch order
        "coder_done": False,  # coder thread will enqueue nothing more
        "passed": set(),      # tickets whose tester passed
        "fail": None,         # (issue, step) of the first failure
        "halt": False,        # no new coder steps
        "stopped": None,      # (issue, step) when a stop ended a step
        "paused": False,
        "crash": None,
    }

    def _sync_current() -> None:
        first = run.inflight[0] if run.inflight else None
        run.current_issue = first["issue"] if first else None
        run.current_step = first["step"] if first else None
        run.step_started_at = first.get("started_at") if first else None

    def _do_step(issue: int, step: str) -> tuple[bool, str]:
        entry = {"issue": issue, "step": step, "started_at": _now()}
        t0 = time.monotonic()
        with cond:
            run.inflight.append(entry)
            _sync_current()
        save_run(run, repo_root)
        _emit(run, "step_started", ticket=issue, step=step)

        step_cwd = config.worktree_for(step) if config else cwd
        prompt = (config.prompt_for(step, f"https://github.com/{run.repo}/issues/{issue}")
                  if config else None)
        if prompt and run.sprint_branch:
            extra = sprint_branch_instructions(step, run.sprint_branch)
            if extra:
                prompt = prompt.rstrip() + "\n\n" + extra
        if prompt and step == "tester" and run.sprint_branch:
            prompt = prompt.rstrip() + "\n\n" + _PIPELINE_TESTER_NOTE
        model = config.model_for(step) if config else None

        _CURRENT.last_usage = None
        _CURRENT.stop_reason = None
        started = _now()
        s0 = time.monotonic()
        try:
            with sem:  # queue rather than exceed the concurrency budget
                ok, detail = spawn(step, issue, run.repo, cwd=step_cwd,
                                   baseline_note=baseline_note, prompt=prompt, model=model)
            _record_step_telemetry(run, step, issue, started, time.monotonic() - s0, ok)
            if ok and verify is not None:
                advanced, why = verify(step=step, issue=issue, repo=run.repo, report=detail)
                if not advanced:
                    ok = False
                    detail = f"agent completed but ticket did not advance: {why}\n\n{detail}"
            if ok and verify is not None and step == "tester":
                ok, why = _check_tester_merge(run, issue, step_cwd, merge_check)
                if not ok:
                    detail = f"{why}\n\n{detail}"
        finally:
            with cond:
                run.inflight[:] = [e for e in run.inflight if e is not entry]
                _sync_current()
        with cond:
            run.outcomes.append(StepOutcome(
                issue=issue, step=step, ok=ok, detail=detail,
                duration_s=round(time.monotonic() - t0, 1),
                selected_tests=_selected_tests(step, issue, repo_root)))
            if not ok:
                _apply_stall_reason(run)
        _emit(run, "step_finished", ticket=issue, step=step, ok=ok,
              duration_s=run.outcomes[-1].duration_s)
        save_run(run, repo_root)
        return ok, detail

    def _worker(name: str, fn) -> None:
        _CURRENT.run_id, _CURRENT.repo_root, _CURRENT.run = run.run_id, repo_root, run
        _CURRENT.pipelined = True
        try:
            fn()
        except BaseException as exc:  # noqa: BLE001
            with cond:
                st["crash"] = exc
                st["halt"] = True
                cond.notify_all()
        finally:
            with cond:
                if name == "coder":
                    st["coder_done"] = True
                cond.notify_all()
            _CURRENT.run_id = _CURRENT.repo_root = _CURRENT.run = None
            _CURRENT.pipelined = False

    def _record_failure(issue: int, step: str, ok: bool) -> bool:
        """True when this step ended the run (failure or stop)."""
        if ok:
            return False
        with cond:
            if stop_requested(run.run_id, repo_root):
                st["stopped"] = st["stopped"] or (issue, step)
            elif st["fail"] is None:
                st["fail"] = (issue, step)
                _emit(run, "ticket_failed", ticket=issue, step=step,
                      detail=str(run.outcomes[-1].detail)[:500])
            st["halt"] = True
            cond.notify_all()
        return True

    def _coder() -> None:
        for issue in todo:
            with cond:
                # Dependencies: wait for the dependency's *tester* to pass and merge.
                # In-sprint dependencies only; run.tickets was dependency-ordered
                # up front so a dependency never sits behind its dependent (#2955).
                deps = [d for d in (_safe_deps(deps_fn, issue) or [])
                        if d in order and d != issue and d not in run.skipped]
                while (not st["halt"]
                       and any(d not in st["passed"] for d in deps)):
                    cond.wait(timeout=1.0)
                if st["halt"]:
                    return
            if stop_requested(run.run_id, repo_root):
                with cond:
                    st["stopped"] = st["stopped"] or (issue, "coder")
                    st["halt"] = True
                return
            if pause_requested(run.run_id, repo_root):
                with cond:
                    st["paused"] = True
                    st["halt"] = True
                return
            if _skip_coder_for_step_retry(run, issue, verify):
                ok = True
            else:
                ok, _ = _do_step(issue, "coder")
            if _record_failure(issue, "coder", ok):
                return
            with cond:
                st["queue"].append(issue)
                cond.notify_all()

    def _tester() -> None:
        while True:
            with cond:
                while not st["queue"] and not st["coder_done"]:
                    cond.wait(timeout=1.0)
                if st["fail"] is not None or st["stopped"] is not None or st["crash"]:
                    return  # leave later tickets at SIT (resumable)
                if not st["queue"]:
                    return
                issue = st["queue"].pop(0)
            if stop_requested(run.run_id, repo_root):
                with cond:
                    st["stopped"] = st["stopped"] or (issue, "tester")
                    st["halt"] = True
                    cond.notify_all()
                return
            ok, _ = _do_step(issue, "tester")
            if _record_failure(issue, "tester", ok):
                return
            with cond:
                st["passed"].add(issue)
                cond.notify_all()
            _emit(run, "queue_advanced", ticket=issue, remaining=run.remaining())
            save_run(run, repo_root)

    _clear_flag(skip_flag_path(run.run_id, repo_root))  # skip is not supported when pipelined
    threads = [threading.Thread(target=_worker, args=(n, f), daemon=True,
                                name=f"dispatch-{run.run_id}-{n}")
               for n, f in (("coder", _coder), ("tester", _tester))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    run.inflight.clear()
    _sync_current()
    if st["crash"] is not None:
        raise st["crash"]
    if st["stopped"] is not None or (st["fail"] is None and stop_requested(run.run_id, repo_root)):
        issue, step = st["stopped"] or (None, None)
        return _stopped(run, repo_root, issue, step)
    if st["fail"] is not None:
        issue, step = st["fail"]
        run.status = "failed"
        run.failed_issue = issue
        run.failed_step = step
        run.finished_at = _now()
        save_run(run, repo_root)
        _emit_stalled(run, issue, step)
        _emit(run, "run_finished", status="failed")
        return run
    if st["paused"]:
        run.status = "paused"
        save_run(run, repo_root)
        _clear_flag(pause_flag_path(run.run_id, repo_root))
        return run
    save_run(run, repo_root)
    return None


def _execute_run_inner(
    run: DispatchRun,
    *,
    repo_root: Path,
    cwd: Path,
    baseline_note: str = "run the suite and compare against the recorded baseline.",
    spawn: Optional[Callable[..., tuple[bool, str]]] = None,
    config: Optional[ProjectDispatchConfig] = None,
    verify: Optional[Callable[..., tuple[bool, str]]] = _default_verify,
    deps_fn: Optional[Callable[[int], list[int]]] = None,
    merge_check: Optional[Callable[..., Optional[bool]]] = None,
) -> DispatchRun:
    """Run every ticket through coder then tester, in the order given.

    Tickets are first reordered so in-sprint ``Depends on: #N`` dependencies run
    before their dependents. By default (continue-on-failure, #2912) a failed
    ticket does not stop the run: independent later tickets still run, but any
    ticket whose dependency failed or is itself skipped is skipped with reason
    ``dependency_failed``, and one whose dependencies could not be determined
    (fetch error) is skipped with ``dependency_unknown``. Skipped tickets stay in
    backlog. With ``stop_on_failure`` or a pipelined run the first failed step
    ends the run.

    When a sprint branch is active (``run.sprint_branch`` is set), runs the
    once-per-sprint reviewer then documentor steps (issue #2343) and opens a PR
    from ``sprint/sprint-N`` into ``develop`` after they succeed (#2329).
    """
    spawn = spawn or default_spawn
    run.status = "running"
    run.started_at = run.started_at or _now()
    save_run(run, repo_root)
    _emit(run, "run_started", sprint=run.sprint_label, tickets=list(run.tickets))

    _reorder_for_dependencies(run, deps_fn, verify, repo_root)

    if run.pipeline:
        early = _run_pipelined(
            run, repo_root=repo_root, cwd=cwd, baseline_note=baseline_note,
            spawn=spawn, config=config, verify=verify, deps_fn=deps_fn,
            merge_check=merge_check)
        if early is not None:
            return early

    keep_going = not run.stop_on_failure and not run.pipeline
    if keep_going:
        deps_fn = deps_fn or (_default_deps(run) if verify is not None else (lambda _i: []))
    for issue in ([] if run.pipeline else run.tickets):
        if issue in run.skipped:
            continue
        if keep_going:
            deps = _safe_deps(deps_fn, issue)
            reason = None
            if deps is None:
                reason = "dependency_unknown"
            else:
                blockers = set(run.failed_tickets) | set(run.dependency_skipped)
                if any(d in blockers for d in deps):
                    reason = "dependency_failed"
            if reason:
                # Stays in backlog: no label change, no agent spawned.
                run.dependency_skipped.append(issue)
                _emit(run, "ticket_skipped", ticket=issue, reason=reason)
                save_run(run, repo_root)
                continue
        # Pause only between tickets: the previous one ran to completion (#2500).
        if pause_requested(run.run_id, repo_root):
            run.status = "paused"
            run.current_issue = None
            run.current_step = None
            save_run(run, repo_root)
            _clear_flag(pause_flag_path(run.run_id, repo_root))
            return run
        # A skip flag raised while no agent was running targets no ticket.
        _clear_flag(skip_flag_path(run.run_id, repo_root))
        for step in STEPS:
            if stop_requested(run.run_id, repo_root):
                return _stopped(run, repo_root, issue, step)

            if step == "coder" and _skip_coder_for_step_retry(run, issue, verify):
                continue

            run.current_issue = issue
            run.current_step = step
            run.step_started_at = _now()
            _step_t0 = time.monotonic()
            save_run(run, repo_root)
            _emit(run, "step_started", ticket=issue, step=step)

            # Per-step prompt, worktree and model come from the project's
            # sprint.yaml. coder and tester have separate clones (#2325).
            step_cwd = config.worktree_for(step) if config else cwd
            step_prompt = (
                config.prompt_for(step, f"https://github.com/{run.repo}/issues/{issue}")
                if config else None
            )
            if step_prompt and run.sprint_branch:
                extra = sprint_branch_instructions(step, run.sprint_branch)
                if extra:
                    step_prompt = step_prompt.rstrip() + "\n\n" + extra
            step_model = config.model_for(step) if config else None

            _CURRENT.last_usage = None
            _CURRENT.stop_reason = None
            _spawn_started = _now()
            _spawn_t0 = time.monotonic()
            ok, detail = spawn(
                step, issue, run.repo,
                cwd=step_cwd,
                baseline_note=baseline_note,
                prompt=step_prompt,
                model=step_model,
            )
            _record_step_telemetry(run, step, issue, _spawn_started,
                                   time.monotonic() - _spawn_t0, ok)

            # An agent that ran cleanly has not necessarily moved the ticket
            # (issue #2328). Check its verdict and the board before believing it.
            if ok and verify is not None:
                advanced, why = verify(step=step, issue=issue, repo=run.repo, report=detail)
                if not advanced:
                    ok = False
                    detail = f"agent completed but ticket did not advance: {why}\n\n{detail}"
            if ok and verify is not None and step == "tester":
                ok, why = _check_tester_merge(run, issue, step_cwd, merge_check)
                if not ok:
                    detail = f"{why}\n\n{detail}"

            if skip_requested(run.run_id, repo_root) and not stop_requested(run.run_id, repo_root):
                _clear_flag(skip_flag_path(run.run_id, repo_root))
                run.skipped.append(issue)
                run.current_issue = None
                run.current_step = None
                save_run(run, repo_root)
                _emit(run, "step_finished", ticket=issue, step=step, ok=False, skipped=True)
                break

            run.outcomes.append(StepOutcome(
                issue=issue, step=step, ok=ok, detail=detail,
                duration_s=round(time.monotonic() - _step_t0, 1),
                selected_tests=_selected_tests(step, issue, repo_root)))
            _emit(run, "step_finished", ticket=issue, step=step, ok=ok,
                  duration_s=run.outcomes[-1].duration_s)

            # Stop killed the agent mid-step: that is a stop, not a failure.
            if not ok and stop_requested(run.run_id, repo_root):
                return _stopped(run, repo_root, issue, step)

            if not ok and keep_going and _CURRENT.stop_reason not in (_stall.STALLED, _stall.CRASHED):
                # Mark this ticket failed and move on to the next independent one.
                run.failed_tickets.append(issue)
                if run.failed_issue is None:
                    run.failed_issue = issue
                    run.failed_step = step
                run.current_issue = None
                run.current_step = None
                save_run(run, repo_root)
                _emit(run, "ticket_failed", ticket=issue, step=step, detail=str(detail)[:500])
                break

            if not ok:
                run.status = "failed"
                run.failed_issue = issue
                run.failed_step = step
                run.current_issue = None
                run.current_step = None
                run.finished_at = _now()
                _apply_stall_reason(run)
                save_run(run, repo_root)
                _emit(run, "ticket_failed", ticket=issue, step=step, detail=str(detail)[:500])
                _emit_stalled(run, issue, step)
                _emit(run, "run_finished", status="failed")
                return run

            save_run(run, repo_root)
            if step == STEPS[-1]:
                _emit(run, "queue_advanced", ticket=issue, remaining=run.remaining())

    if run.failed_tickets:
        merged = {o.issue for o in run.outcomes if o.step == "tester" and o.ok}
        if not merged:  # nothing to wrap up or open a PR for
            run.status = "failed"
            run.current_issue = None
            run.current_step = None
            run.finished_at = _now()
            save_run(run, repo_root)
            _emit(run, "run_finished", status="failed")
            return run

    # Once-per-sprint wrap-up before the sprint→develop PR (issue #2343).
    # Skipped when there is no sprint branch — there is nothing to review/doc
    # against, and no PR to gate.
    if run.sprint_branch:
        for step in WRAPUP_STEPS:
            if stop_requested(run.run_id, repo_root):
                return _stopped(run, repo_root, None, step)

            if _wrapup_skipped(step):
                run.outcomes.append(StepOutcome(
                    issue=0, step=step, ok=True,
                    detail="skipped via COMMANDER_SKIP_* escape hatch",
                ))
                continue

            run.current_issue = None
            run.current_step = step
            save_run(run, repo_root)

            step_cwd = config.worktree_for(step) if config else cwd
            spawn_kwargs = {}
            if step == "reviewer":
                refs = reviewer_refs(run, step_cwd)
                result_file = _reviewer_result_path(run, repo_root)
                try:
                    result_file.unlink()
                except OSError:
                    pass
                spawn_kwargs["extra_env"] = {
                    **reviewer_env(run.repo), **refs,
                    "REVIEW_RESULT_FILE": str(result_file)}
            _CURRENT.last_usage = None
            _CURRENT.stop_reason = None
            _spawn_started = _now()
            _spawn_t0 = time.monotonic()
            ok, detail = spawn(
                step, 0, run.repo,
                cwd=step_cwd,
                baseline_note=baseline_note,
                prompt=build_wrapup_prompt(
                    step, run, spawn_kwargs.get("extra_env") if step == "reviewer" else None),
                model=_wrapup_model(step, config),
                **spawn_kwargs,
            )
            _record_step_telemetry(run, step, 0, _spawn_started,
                                   time.monotonic() - _spawn_t0, ok)
            run.outcomes.append(StepOutcome(issue=0, step=step, ok=ok, detail=detail))
            _emit(run, "step_finished", step=step, ok=ok)
            if ok and step == "reviewer":
                ok = _settle_reviewer(run, detail, spawn, step_cwd, config,
                                      baseline_note, spawn_kwargs, repo_root)

            if not ok and stop_requested(run.run_id, repo_root):
                return _stopped(run, repo_root, None, step)

            if not ok:
                run.status = "failed"
                run.failed_step = step
                run.current_issue = None
                run.current_step = None
                run.finished_at = _now()
                _apply_stall_reason(run)
                save_run(run, repo_root)
                _emit_stalled(run, None, step)
                _emit(run, "run_finished", status="failed")
                return run

            save_run(run, repo_root)

    run.status = "done"
    run.current_issue = None
    run.current_step = None
    run.finished_at = _now()

    # Sprint-branch model: all tickets merged into sprint/sprint-N.  Open
    # the one PR that brings the sprint into develop (#2329). Only reached
    # after reviewer + documentor succeed (or are skipped) — #2343.
    if run.sprint_branch:
        step_cwd = config.worktree_for("coder") if config else cwd
        bad = _unmerged_ticket_commits(run, step_cwd)
        if bad:
            run.status = "failed"
            run.failed_step = "sprint_guard"
            run.error = "unmerged/failed ticket code on sprint branch: " + ", ".join(
                f"#{n}" for n in bad)
            run.sprint_pr_error = run.error
            save_run(run, repo_root)
            _emit(run, "run_finished", status=run.status)
            return run
        test_python = resolve_test_python(config)
        pr_kwargs = {"python": test_python} if test_python else {}
        pr_num = _open_sprint_pr(run, cwd=step_cwd, **pr_kwargs)
        run.sprint_pr_number = pr_num
        # The once-per-sprint full suite + baseline gate refusing blocks sprint
        # completion and names the failing tests (#2707).
        if pr_num is None and (run.sprint_pr_error or "").startswith("baseline gate refused"):
            run.status = "failed"
            run.failed_step = "full_suite"
            run.error = run.sprint_pr_error
            run.sprint_failure = _full_suite_failure(run.sprint_pr_error)
            run.sprint_failure_tests = _full_suite_failed_tests(run.sprint_pr_error) or None

    if run.failed_tickets and run.status == "done":
        run.stop_reason = "completed_with_failures"
    save_run(run, repo_root)
    _emit(run, "run_finished", status=run.status)
    return run


def start_run(
    sprint_label: str,
    tickets: list[int],
    *,
    repo: Optional[str],
    repo_root: Path,
    cwd: Path,
    baseline_note: str = "run the suite and compare against the recorded baseline.",
    spawn: Optional[Callable[..., tuple[bool, str]]] = None,
    config: Optional[ProjectDispatchConfig] = None,
    verify: Optional[Callable[..., tuple[bool, str]]] = _default_verify,
    background: bool = True,
    sprint_branch: Optional[str] = None,
    started_by: Optional[str] = None,
    pipeline: Optional[bool] = None,
    deps_fn: Optional[Callable[[int], list[int]]] = None,
    stop_on_failure: bool = False,
    summary_issues: Optional[bool] = None,
    on_created: Optional[Callable[[str], None]] = None,
    resumed_from: Optional[str] = None,
) -> DispatchRun:
    """Create a run and start it. Returns the handle immediately when backgrounded.

    ``tickets`` is used exactly as given — this function does not sort, dedupe,
    or topologically order it.

    ``sprint_branch`` is set by the dispatch endpoint after creating
    ``sprint/sprint-N`` (#2329); when set, execute_run opens a PR from the
    sprint branch into develop after all tickets succeed.
    """
    run = DispatchRun(
        run_id=uuid.uuid4().hex[:12],
        sprint_label=sprint_label,
        tickets=list(tickets),
        repo=repo,
        started_at=_now(),
        sprint_branch=sprint_branch,
        started_by=started_by,
        stop_on_failure=stop_on_failure,
        cwd=str(cwd),
        provider=_run_provider(),
        resumed_from=resumed_from,
        resumed_at=_now() if resumed_from else None,
        # Request override wins; else sprint.yaml ``dispatch.pipeline``; default sequential.
        pipeline=bool(pipeline) if pipeline is not None else bool(config and config.pipeline),
    )
    save_run(run, repo_root)
    if on_created is not None:
        on_created(run.run_id)  # before any ticket runs (#3049)

    if not background:
        return execute_run(
            run, repo_root=repo_root, cwd=cwd, baseline_note=baseline_note,
            spawn=spawn, config=config, verify=verify, deps_fn=deps_fn,
            summary_issues=summary_issues,
        )

    thread = threading.Thread(
        target=execute_run,
        args=(run,),
        kwargs={
            "repo_root": repo_root,
            "cwd": cwd,
            "baseline_note": baseline_note,
            "spawn": spawn,
            "config": config,
            "verify": verify,
            "deps_fn": deps_fn,
            "summary_issues": summary_issues,
        },
        daemon=True,
        name=f"dispatch-{run.run_id}",
    )
    thread.start()
    return run


def list_sprint_runs(repo_root: Path, sprint_label: Optional[str], repo: Optional[str] = None) -> list[dict]:
    """Every dispatch / overnight / queue run for a sprint, newest first (#2696).

    Local run files only — no GitHub. Scans the project root and Commander's own
    runtime dir (cross-project dispatch writes under the latter); de-duplicates
    by run id.
    """
    roots = [runtime_dir(repo_root)]
    crt = runtime_dir(_COMMANDER_ROOT)
    if crt not in roots:
        roots.append(crt)
    seen: set[str] = set()
    items: list[dict] = []
    for root in roots:
        if not root.is_dir():
            continue
        for kind, pat, idkey in (("dispatch", "dispatch-*.json", "run_id"),
                                 ("overnight", "overnight-*.json", "overnight_id"),
                                 ("queue", "queue-*.json", "run_id")):
            for f in sorted(root.glob(pat)):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001
                    continue
                if not isinstance(data, dict):
                    continue
                if sprint_label is not None and data.get("sprint_label") != sprint_label:
                    continue
                if repo:
                    rr = data.get("repo") or ""
                    if rr and rr != repo and not _repo_aliases_match(rr, repo):
                        continue
                rid = data.get(idkey) or data.get("run_id") or f.stem
                if (kind, rid) in seen:
                    continue
                seen.add((kind, rid))
                items.append(_run_summary(kind, rid, data, root))
    items.sort(key=lambda r: r.get("started_at") or "", reverse=True)
    return items


def _dispatch_counts(data: dict) -> tuple[int, int, int]:
    outs = data.get("outcomes") or []
    done = {o.get("issue") for o in outs if o.get("step") == "tester" and o.get("ok")}
    failed = {o.get("issue") for o in outs if not o.get("ok") and o.get("issue")}
    if data.get("failed_issue") is not None:
        failed.add(data["failed_issue"])
    if data.get("status") == "done":
        remaining = 0
    else:
        remaining = len(data.get("remaining") or [])
    return len(done), len(failed), remaining


def _run_summary(kind: str, rid: str, data: dict, root: Path) -> dict:
    status = data.get("status")
    if kind == "overnight":
        done = failed = remaining = 0
        ids = data.get("dispatch_run_ids") or []
        done_issues: set = set()
        last: dict = {}
        for did in ids:
            try:
                last = json.loads((root / f"dispatch-{did}.json").read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            done_issues |= {o.get("issue") for o in last.get("outcomes") or []
                            if o.get("step") == "tester" and o.get("ok")}
        if last:
            _, failed, remaining = _dispatch_counts(last)
            done = len(done_issues)
        elif status == "done":
            remaining = 0
        else:
            remaining = len(data.get("tickets") or [])
        if status == "done":
            remaining = 0
    else:
        done, failed, remaining = _dispatch_counts(data)
    active = status in ("queued", "running", "dispatching", "retrying", "paused")
    reason = None if active else derive_stop_reason(data)
    return {
        "run_id": rid,
        "kind": kind,
        "started_at": data.get("started_at") or None,
        "finished_at": data.get("finished_at") or None,
        "status": status,
        "stop_reason": reason,
        "done": done,
        "failed": failed,
        "remaining": remaining,
        "summary_issue_number": data.get("summary_issue_number"),
        "summary_issue_url": data.get("summary_issue_url"),
        "summary_issue_error": data.get("summary_issue_error"),
        "reviewer_findings": data.get("reviewer_findings"),
        "reviewer_follow_ups": data.get("reviewer_follow_ups") or [],
        "reviewer_warning": data.get("reviewer_warning"),
    }
