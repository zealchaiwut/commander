"""Sprint endpoints (extracted from server.py, issue #795).

The movable sprint surfaces of the API. Service logic lives in the sibling
``sprints_service`` module; the request/response models for the two POST
bodies are declared here (they were single-use in the monolith and move with
the routes).

Out of this wave (pinned to server.py by pre-existing tests the AC forbids
modifying): the sprint *lifecycle* handlers — run_sprint_managed, rerun_sprint,
finish_sprint, set_sprint_status — plus get_sprint_management_issues,
get_sprint_estimate_vs_actual, get_sprint_estimate_summary and
get_sprint_branch_status.
"""
from fastapi import Depends, APIRouter, HTTPException, Request
from github_client import require_local_only as _require_local_only
from pydantic import BaseModel

import config

from . import brief
from . import overnight_queue
from . import sprints_service
from .board_cache import invalidate_board

router = APIRouter(tags=["sprints"])

# Brief assembly endpoints (issue #839) ride on this already-mounted router so
# no route lands in server.py (COMMANDER_GATE_MONOLITH, issue #761). The brief
# router declares full paths and carries no prefix, so include_router mounts
# them unchanged.
router.include_router(brief.router)
router.include_router(overnight_queue.router)  # overnight queue API (#2706)

class SprintOrderBody(BaseModel):
    order: list[str]


class PlanNextSprintBody(BaseModel):
    project: str
    # When a pending-sign-off draft already exists, the client re-submits with
    # replace=true after confirming the prompt (issue #861, AC11).
    replace: bool = False


class SprintGoalBody(BaseModel):
    project: str
    sprint_label: str
    goal: str


@router.get("/api/sprints")
def get_sprints():
    return sprints_service.get_sprints()


@router.get("/api/sprints/goal")
def get_sprint_goal(project: str, sprint: str):
    """Return the persisted sprint goal for a project/sprint."""
    return sprints_service.get_sprint_goal(project, sprint)


@router.post("/api/sprints/goal")
def save_sprint_goal(body: SprintGoalBody):
    """Persist sprint goal to .commander/sprints/<label>-goal.txt."""
    result = sprints_service.save_sprint_goal(body.project, body.sprint_label, body.goal)
    invalidate_board(body.project)
    return result


@router.get("/api/sprints/order")
def get_sprint_order(project: str):
    """Return the persisted sprint display order for a project slug."""
    return sprints_service.get_sprint_order(project)


@router.post("/api/sprints/order")
def save_sprint_order(project: str, body: SprintOrderBody):
    """Persist sprint display order for a project slug."""
    result = sprints_service.save_sprint_order(project, body.order)
    invalidate_board(project)
    return result


class SprintRerunBody(BaseModel):
    """Body for POST /api/sprints/{label}/rerun (issue #2318)."""

    repo: str | None = None
    dry_run: bool = False


@router.post("/api/sprints/{sprint_label}/rerun")
def rerun_sprint(sprint_label: str, body: SprintRerunBody | None = None):
    """Reset every failed ticket in a sprint back to a dispatchable state.

    Restored per the operator decision on #2314. This is **not** the rerun that
    was deleted in #2250: it keeps the sprint's own label, imposes no ordering,
    and never writes sprint lifecycle state (see #2311 for why each of those
    matters). It also does not dispatch — resetting and running are separate
    calls so a reset can be inspected before anything executes.
    """
    import github_client
    from services.sprint_manager.ticket_retry import reset_sprint

    payload = body or SprintRerunBody()
    repo_root = _commander_repo_root()

    try:
        result = reset_sprint(
            sprint_label,
            github_client=github_client,
            repo=payload.repo,
            repo_root=repo_root,
            dry_run=payload.dry_run,
        )
    except Exception as exc:  # surfaced to the caller rather than a bare 500
        raise HTTPException(status_code=502, detail=f"rerun failed: {exc}") from exc

    if not payload.dry_run and result.reset:
        invalidate_board(payload.repo or "")

    return result.to_dict()


class RetryChildBody(BaseModel):
    """Body for POST /api/sprints/{label}/retry-child (issue #2489)."""

    project: str
    tickets: list[int] = []  # empty -> every failed ticket in the sprint
    mode: str = "ticket"  # "ticket" | "step"
    note: str | None = None


@router.post("/api/sprints/{sprint_label}/retry-child")
def retry_child_sprint(sprint_label: str, body: RetryChildBody):
    """Move failed tickets into a child sprint ``sprint-N.k`` and reset them.

    Does not dispatch; call ``/api/sprints/{child}/dispatch`` afterwards.
    """
    result = sprints_service.retry_child(
        sprint_label, body.project, body.tickets, body.mode, body.note)
    invalidate_board(body.project)
    return result


class SprintDispatchBody(BaseModel):
    """Body for POST /api/sprints/{label}/dispatch (issue #2315 / #2353).

    Non-empty ``tickets`` are executed in the order given — the runner never
    sorts or reorders that list (#2311). When ``tickets`` is empty (or
    ``all`` is true), open issues for the sprint label are resolved from the
    issues mirror and ordered by ascending issue number unless
    ``order="dag"``.
    """

    tickets: list[int] = []
    all: bool = False
    order: str | None = None  # "dag" | None (default: ascending issue number)
    repo: str | None = None
    cwd: str | None = None
    # Pipeline coder N+1 with tester N (#2510); None defers to sprint.yaml dispatch.pipeline.
    pipeline: bool | None = None
    # True keeps the old behaviour: stop the run at the first failed ticket (#2912).
    stop_on_failure: bool = False
    baseline_note: str | None = None
    # "ui" from the dashboard, "claude-code:<session>" from a Claude Code
    # session; absent -> "api" (#2495).
    started_by: str | None = None
    # Mobile Dispatch sheet (#2938). ``mode`` opts into queue-instead-of-409:
    # "overnight" retries failures as child sprints, "once" does not. Absent
    # (desktop, Claude Code) keeps the historical behaviour incl. the 409.
    mode: str | None = None
    signoff: bool = False
    # "Merge into develop when green" (#3087); False leaves the sprint PR for the operator.
    merge: bool = True


def _commander_repo_root():
    from pathlib import Path

    return Path(config.__file__).resolve().parent.parent.parent


def _apply_dag_order(sprint_label: str, project: str, tickets: list[int]) -> list[int]:
    """Reorder ``tickets`` using the existing DAG preview; keep unknowns last."""
    preview = sprints_service.dag_order_preview(sprint_label, project)
    new_order = preview.get("new_order") or []
    ticket_set = set(tickets)
    ordered = [n for n in new_order if n in ticket_set]
    seen = set(ordered)
    return ordered + [n for n in tickets if n not in seen]


def _resolve_dispatch_tickets(
    sprint_label: str,
    body: SprintDispatchBody,
    *,
    repo: str | None,
) -> list[int]:
    """Resolve the ticket list for a dispatch call (issue #2353).

    Explicit non-empty ``tickets`` win (order preserved). Otherwise open
    issues for the exact sprint label are loaded (child labels like
    ``sprint-N.1`` are excluded). Default order is ascending issue number;
    ``order="dag"`` uses :func:`sprints_service.dag_order_preview`.
    """
    if body.tickets:
        tickets = list(body.tickets)
    else:
        import github_client
        from services.sprint_manager.ticket_retry import open_issue_numbers_for_label

        tickets = open_issue_numbers_for_label(github_client, sprint_label, repo)

    if not tickets:
        raise HTTPException(
            status_code=400,
            detail=(
                f"no open tickets for label {sprint_label!r}"
                if not body.tickets
                else "tickets must not be empty"
            ),
        )

    if (body.order or "").lower() == "dag":
        if not repo:
            raise HTTPException(
                status_code=400,
                detail="order=dag requires repo (or sprint.yaml repo_name)",
            )
        tickets = _apply_dag_order(sprint_label, repo, tickets)

    return tickets


def _ensure_sprint_branch_best_effort(sprint_label, repo, cwd):
    if not repo:
        return None
    try:
        from services.sprint_manager.sprint_branch import ensure_sprint_branch  # noqa: PLC0415
        return ensure_sprint_branch(sprint_label, repo, cwd=str(cwd))
    except Exception as exc:
        import logging as _logging
        _logging.getLogger(__name__).warning(
            "sprint branch creation failed for %s/%s: %s", repo, sprint_label, exc,
        )
        return None


def _refuse_if_dispatch_active(repo_root, sprint_label, repo):
    """409 when a dispatch for this sprint/repo is already queued or running.

    Kept for existing callers/tests; the dispatch/overnight endpoints now use
    ``_reuse_or_refuse_active`` (#2697).
    """
    from services.sprint_manager.dispatch_runner import list_dispatch_runs  # noqa: PLC0415
    active = list_dispatch_runs(repo_root, sprint_label=sprint_label, repo=repo)
    if active:
        raise HTTPException(
            status_code=409,
            detail=(
                f"a dispatch for {sprint_label} is already active "
                f"(run {active[0].get('run_id')}); stop it or wait for it to finish"
            ),
        )


def _reuse_or_refuse_active(repo_root, sprint_label, repo):
    """Handle an already-active run in this project (#2697).

    Same sprint running -> return the existing run payload with
    ``reused: true`` (no new run). A different sprint running in the same
    project -> 409 with ``running_label`` and ``run_id``. Runs in other
    projects are ignored by the repo filter. Returns None when clear.
    """
    from fastapi.responses import JSONResponse  # noqa: PLC0415
    from services.sprint_manager.dispatch_runner import list_dispatch_runs  # noqa: PLC0415
    active = list_dispatch_runs(repo_root, repo=repo)
    if not active:
        return None
    same = [r for r in active if r.get("sprint_label") == sprint_label]
    if same:
        return {**same[0], "reused": True}
    other = active[0]
    return JSONResponse(
        status_code=409,
        content={
            "detail": (
                f"sprint {other.get('sprint_label')} is already running "
                f"(run {other.get('run_id')}); wait for it to finish or stop it"
            ),
            "running_label": other.get("sprint_label"),
            "run_id": other.get("run_id"),
        },
    )


def _started_by(request: Request, body_value: str | None) -> str:
    """``Claude Code`` when X-Commander-Client: claude-code (#2862); else the old value."""
    client = (request.headers.get("x-commander-client") or "").strip().lower()
    if client == "claude-code":
        return "Claude Code"
    return (body_value or "").strip() or "api"


def _ops_for(repo, body):
    """Queue ops; with ``merge`` off the complete step does nothing (#3087)."""
    import dataclasses  # noqa: PLC0415
    from . import overnight_queue as oqr  # noqa: PLC0415
    ops = oqr._build_ops(repo, body.signoff and body.merge)
    if body.merge:
        return ops
    return dataclasses.replace(ops, complete=lambda sprint, uat_signoff: {"ok": True, "merged": 0})


def _dispatch_or_queue(sprint_label, body, repo, repo_root):
    """Mobile dispatch (#2938): start now when the project is idle, else queue.

    Both go through the overnight queue service so ``signoff`` is honoured the
    same way. A running project yields 200 ``status: queued`` naming the
    running sprint -- never a 409.
    """
    from services.sprint_manager import overnight_queue_service as svc  # noqa: PLC0415
    from services.sprint_manager.dispatch_runner import list_dispatch_runs  # noqa: PLC0415
    from . import overnight_queue as oqr  # noqa: PLC0415

    mode = (body.mode or "").lower()
    if mode not in ("overnight", "once"):
        raise HTTPException(status_code=400, detail="mode must be 'overnight' or 'once'")
    if not repo:
        raise HTTPException(status_code=400, detail="repo is required to dispatch")

    active = list_dispatch_runs(repo_root, repo=repo)
    same = [r for r in active if r.get("sprint_label") == sprint_label]
    if same:
        return {**same[0], "reused": True, "status": "started", "sprint_label": sprint_label}
    running = active[0].get("sprint_label") if active else None

    def _clear() -> bool:
        return not list_dispatch_runs(repo_root, repo=repo)

    rec = svc.create_queue(
        project=repo, sprints=[sprint_label], signoff=body.signoff, stop_after=None,
        max_child_retries=svc.DEFAULT_MAX_CHILD_RETRIES if mode == "overnight" else 0,
        repo_root=repo_root, ops=_ops_for(repo, body),
        wait_fn=_clear if running else None,
    )
    out = {"queue_id": rec["queue_id"], "sprint_label": sprint_label, "mode": mode,
           "signoff": body.signoff and body.merge, "merge": body.merge,
           "status": "queued" if running else "started"}
    if running:
        out["queued_after"] = running
    return out


@router.post("/api/sprints/{sprint_label}/dispatch")
def dispatch_sprint(sprint_label: str, body: SprintDispatchBody, request: Request):
    """Start a dispatch run for a sprint and return its handle (issue #2315).

    The privileged agent spawn happens inside this service, which is the point
    of the #2314 decision: the caller makes an ordinary API call rather than
    elevating anything itself.

    Returns immediately; poll ``GET /api/sprints/dispatch/{run_id}`` for status.

    When ``tickets`` is omitted/empty (or ``all: true``), open issues carrying
    this sprint label are resolved automatically (#2353). Child labels
    (``sprint-N.1``) are not included when dispatching parent ``sprint-N``.
    """
    from pathlib import Path

    from services.sprint_manager.dispatch_runner import (
        DispatchConfigError,
        load_project_config,
        start_run,
    )

    # Empty ``tickets`` (or ``all: true``) resolves open issues for the label
    # (#2353). Explicit non-empty ``tickets`` always win, even with ``all``.
    repo_root = _commander_repo_root()
    cwd = Path(body.cwd) if body.cwd else repo_root
    if not cwd.exists():
        raise HTTPException(status_code=400, detail=f"cwd does not exist: {cwd}")

    # Prompt templates, per-step worktrees and the model come from the target
    # project's .commander/sprint.yaml (issue #2325). A missing or incomplete
    # config is a 400 here rather than a run that starts and silently does
    # nothing — which is what happened before this was read.
    try:
        config = load_project_config(cwd)
    except DispatchConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    kwargs = {}
    if body.baseline_note:
        kwargs["baseline_note"] = body.baseline_note

    repo = body.repo or config.repo_name or None

    if body.mode is not None:
        return _dispatch_or_queue(sprint_label, body, repo, repo_root)

    existing = _reuse_or_refuse_active(repo_root, sprint_label, repo)
    if existing is not None:
        return existing

    if repo:
        from services.sprint_manager.agent_cli import check_gh_token

        token_ok, token_msg = check_gh_token(repo)
        if not token_ok:
            raise HTTPException(status_code=400, detail=token_msg)

    tickets = _resolve_dispatch_tickets(sprint_label, body, repo=repo)

    # Sprint-branch model: create sprint/sprint-N from develop before
    # dispatching tickets so feature branches have a stable base (#2329).
    sprint_branch = None
    if repo:
        try:
            from services.sprint_manager.sprint_branch import ensure_sprint_branch  # noqa: PLC0415
            sprint_branch = ensure_sprint_branch(sprint_label, repo, cwd=str(cwd))
        except Exception as exc:
            # Non-fatal: projects without the sprint-branch model keep working.
            import logging as _logging
            _logging.getLogger(__name__).warning(
                "sprint branch creation failed for %s/%s: %s",
                repo, sprint_label, exc,
            )

    run = start_run(
        sprint_label,
        tickets,
        repo=repo,
        repo_root=repo_root,
        cwd=cwd,
        config=config,
        sprint_branch=sprint_branch,
        started_by=_started_by(request, body.started_by),
        pipeline=body.pipeline,
        stop_on_failure=body.stop_on_failure,
        **kwargs,
    )
    return run.to_dict()


@router.get("/api/sprints/{sprint_label}/runs")
def get_sprint_runs(sprint_label: str, project: str):
    """All dispatch/overnight/queue runs for a sprint, newest first, with stop reasons (#2696)."""
    from project_resolver import resolve_project_repo  # noqa: PLC0415
    from services.sprint_manager.dispatch_runner import list_sprint_runs  # noqa: PLC0415

    repo = resolve_project_repo(project)
    return list_sprint_runs(_commander_repo_root(), sprint_label, repo=repo)


@router.get("/api/sprints/dispatch/{run_id}")
def get_dispatch_run(run_id: str):
    """Live status of a dispatch run: current ticket, step, and outcomes."""
    from services.sprint_manager.dispatch_runner import run_state

    import snapshot_cache  # noqa: PLC0415

    def _load():
        data = run_state(run_id, _commander_repo_root())
        if data is None:
            raise HTTPException(status_code=404, detail=f"unknown dispatch run: {run_id}")
        return data

    return snapshot_cache.serve(("dispatch", run_id), _load)


@router.get("/api/sprints/dispatch/{run_id}/events")
def get_dispatch_run_events(run_id: str):
    """Chronological events for a run: dispatched, babysitter reset, failure (#2502)."""
    from services.sprint_manager.dispatch_runner import run_events

    events = run_events(run_id, _commander_repo_root())
    if events is None:
        raise HTTPException(status_code=404, detail=f"unknown dispatch run: {run_id}")
    return {"run_id": run_id, "events": events}


@router.get("/api/sprints/dispatch/{run_id}/log")
def get_dispatch_step_log(run_id: str, issue: int, step: str, tail: int = 200):
    """Last ``tail`` readable lines of a step's live agent output (#2909)."""
    from fastapi.responses import PlainTextResponse
    from services.sprint_manager.dispatch_runner import tail_dispatch_log

    if not step.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(status_code=400, detail="invalid step")
    lines = tail_dispatch_log(run_id, issue, step, _commander_repo_root(), tail)
    if lines is None:
        raise HTTPException(status_code=404, detail="no log for that step")
    return PlainTextResponse("\n".join(lines) + ("\n" if lines else ""))


@router.get("/api/sprints/dispatch/{run_id}/sprint-log")
def get_dispatch_sprint_log(run_id: str, tail: int = 500):
    """Log of the sprint-level wrap-up failure (full suite gate) (#2994)."""
    from pathlib import Path

    from fastapi.responses import PlainTextResponse
    from services.sprint_manager.dispatch_runner import load_run

    run = load_run(run_id, _commander_repo_root())
    path = ((run or {}).get("sprint_failure") or {}).get("log_path")
    if not path:
        raise HTTPException(status_code=404, detail="no sprint failure log")
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        raise HTTPException(status_code=404, detail="log file missing")
    return PlainTextResponse("\n".join(lines[-max(1, int(tail)):]) + "\n")


@router.get("/api/run/idle", dependencies=[Depends(_require_local_only)])
def get_run_idle(project: str):
    """Last run's result + next ready sprint for the idle Run tab (#2502). No GitHub calls."""
    import db  # noqa: PLC0415
    from project_resolver import resolve_project_repo  # noqa: PLC0415
    from services.sprint_manager.dispatch_runner import list_dispatch_runs  # noqa: PLC0415
    from .brief_service import _build_up_next  # noqa: PLC0415

    repo = resolve_project_repo(project)
    from .mirror_staleness import add_stale  # noqa: PLC0415
    from services.sprint_manager.sprint_state import running_sprints  # noqa: PLC0415
    live = running_sprints(repo, repo_root=_commander_repo_root())
    if live:  # a run in progress is never the "last run"
        return add_stale({
            "running": True,
            "sprint_label": live[0]["sprint_label"],
            "run_id": live[0]["run_id"],
            "last_run": None, "next_sprint": None, "repo": repo,
        }, [repo])
    runs = [r for r in list_dispatch_runs(
                _commander_repo_root(),
                statuses={"queued", "running", "paused", "done", "failed", "stopped", "interrupted"},
                repo=repo)
            if r.get("started_at")]
    last = max(runs, key=lambda r: r["started_at"]) if runs else None
    up = _build_up_next(db, repo, repo.split("/")[-1])
    reason = None
    if last and last.get("status") in ("failed", "interrupted", "stopped"):
        bad = next((o for o in reversed(last.get("outcomes") or []) if not o.get("ok")), None)
        if bad:
            reason = f"{bad.get('step')} {(bad.get('detail') or '').strip()}".strip()
        else:
            reason = last.get("error") or last.get("stop_reason") or None
    return add_stale({
        "running": False,
        "last_run": ({"run_id": last.get("run_id"), "status": last.get("status"),
                      "sprint_label": last.get("sprint_label"),
                      "finished_at": last.get("finished_at") or None,
                      "reason": reason} if last else None),
        "next_sprint": up if up and up.get("ready") and up.get("ticket_count") else None,
        "repo": repo,
    }, [repo])


def _active_run_state(run_id: str, *, allow_paused: bool = False) -> dict:
    from services.sprint_manager.dispatch_runner import run_state

    state = run_state(run_id, _commander_repo_root())
    if state is None:
        raise HTTPException(status_code=404, detail=f"unknown dispatch run: {run_id}")
    ok = {"queued", "running"} | ({"paused"} if allow_paused else set())
    if state.get("status") not in ok:
        raise HTTPException(
            status_code=409,
            detail=f"dispatch run {run_id} is not active (status: {state.get('status')})",
        )
    return state


@router.post("/api/sprints/dispatch/{run_id}/pause")
def pause_dispatch_run(run_id: str):
    """Pause after the current ticket finishes (#2500). Idempotent."""
    from services.sprint_manager.dispatch_runner import request_pause, run_state

    _active_run_state(run_id, allow_paused=True)
    request_pause(run_id, _commander_repo_root())
    return run_state(run_id, _commander_repo_root())


@router.post("/api/sprints/dispatch/{run_id}/skip")
def skip_dispatch_run(run_id: str):
    """Terminate the current ticket's agent, mark it skipped, move on (#2500)."""
    from services.sprint_manager.dispatch_runner import request_skip, run_state

    state = _active_run_state(run_id)
    if state.get("status") != "running" or state.get("current_issue") is None:
        raise HTTPException(
            status_code=409, detail=f"dispatch run {run_id} has no ticket currently running"
        )
    request_skip(run_id, _commander_repo_root())
    return run_state(run_id, _commander_repo_root())


@router.post("/api/sprints/dispatch/{run_id}/stop")
def stop_dispatch_run(run_id: str):
    """Ask a run to stop at the next step boundary.

    Not mid-step: a coder step that has already pushed and labelled SIT is a
    consistent state, and interrupting inside one could leave a ticket
    half-labelled.
    """
    from services.sprint_manager.dispatch_runner import request_stop

    if not request_stop(run_id, _commander_repo_root()):
        raise HTTPException(status_code=404, detail=f"unknown dispatch run: {run_id}")
    return {"run_id": run_id, "stop_requested": True}


class SprintOvernightBody(BaseModel):
    """Body for POST /api/sprints/{label}/overnight (issue #2354).

    ``max_retries`` is the number of retries *after* the first failed dispatch
    (default 2). ``max_retries: 0`` exhausts immediately on first failure.
    Empty ``tickets`` resolves open issues for the label (#2353).
    """

    tickets: list[int] = []
    all: bool = True
    max_retries: int = 2
    repo: str | None = None
    cwd: str | None = None
    baseline_note: str | None = None


@router.post("/api/sprints/{sprint_label}/overnight")
def overnight_sprint(sprint_label: str, body: SprintOvernightBody):
    """Start an overnight babysitter: dispatch, reset, re-dispatch (#2354).

    Returns immediately with ``overnight_id``. Poll
    ``GET /api/sprints/overnight/{overnight_id}``. Stop with
    ``POST /api/sprints/overnight/{overnight_id}/stop``.
    """
    from pathlib import Path

    import github_client
    from services.sprint_manager.dispatch_runner import (
        DispatchConfigError,
        load_project_config,
    )
    from services.sprint_manager.overnight_runner import start_overnight

    repo_root = _commander_repo_root()
    cwd = Path(body.cwd) if body.cwd else repo_root
    if not cwd.exists():
        raise HTTPException(status_code=400, detail=f"cwd does not exist: {cwd}")

    try:
        config = load_project_config(cwd)
    except DispatchConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    repo = body.repo or config.repo_name or None
    # Reuse dispatch resolution (empty / all → open issues for label).
    dispatch_body = SprintDispatchBody(
        tickets=list(body.tickets),
        all=body.all if not body.tickets else False,
        repo=repo,
        cwd=str(cwd),
        baseline_note=body.baseline_note,
    )
    existing = _reuse_or_refuse_active(repo_root, sprint_label, repo)
    if existing is not None:
        return existing
    tickets = _resolve_dispatch_tickets(sprint_label, dispatch_body, repo=repo)

    if body.max_retries < 0:
        raise HTTPException(status_code=400, detail="max_retries must be >= 0")

    run = start_overnight(
        sprint_label,
        tickets,
        repo=repo,
        repo_root=repo_root,
        cwd=cwd,
        max_retries=body.max_retries,
        config=config,
        github_client=github_client,
        background=True,
        sprint_branch=_ensure_sprint_branch_best_effort(sprint_label, repo, cwd),
    )
    return run.to_dict()


@router.get("/api/sprints/overnight/{overnight_id}")
def get_overnight_run(overnight_id: str):
    """Status of an overnight babysitter run (#2354)."""
    from services.sprint_manager.overnight_runner import load_overnight

    data = load_overnight(overnight_id, _commander_repo_root())
    if data is None:
        raise HTTPException(
            status_code=404, detail=f"unknown overnight run: {overnight_id}"
        )
    return data


@router.post("/api/sprints/overnight/{overnight_id}/stop")
def stop_overnight_run(overnight_id: str):
    """Stop an overnight run at the next dispatch/retry boundary (#2354)."""
    from services.sprint_manager.overnight_runner import request_stop

    if not request_stop(overnight_id, _commander_repo_root()):
        raise HTTPException(
            status_code=404, detail=f"unknown overnight run: {overnight_id}"
        )
    return {"overnight_id": overnight_id, "stop_requested": True}


class CompleteAfterDispatchBody(BaseModel):
    """Body for POST /api/sprints/{label}/complete-after-dispatch (#2357).

    ``uat_signoff`` default false: merge the sprint→develop PR only.
    When true, runs the existing Finish path (merge + close UAT issues).
    ``preview`` / ``dry_run`` reports the plan without mutating.
    """

    project: str
    uat_signoff: bool = False
    preview: bool = False
    dry_run: bool = False
    # Autopilot passes its current run so only that run's PR is merged (#3048).
    run_id: str | None = None


def _finish_summary_error(finish_result) -> str | None:
    """``summary_error`` from a finish result (dict or JSONResponse), if any."""
    import json as _json
    if isinstance(finish_result, dict):
        return finish_result.get("summary_error")
    try:
        return _json.loads(finish_result.body).get("summary_error")
    except Exception:  # noqa: BLE001
        return None


def _finish_errors(finish_result) -> tuple[list[str], bool]:
    """(errors, merge_failed) from a finish result (dict or JSONResponse).

    Errors starting with "PR merge" mean the sprint PR was not merged; any other
    error (issue close, plan.json) happened after a successful merge (#3093).
    """
    import json as _json
    data = finish_result
    if not isinstance(data, dict):
        try:
            data = _json.loads(finish_result.body)
        except Exception:  # noqa: BLE001
            data = {}
    errors = [str(e) for e in (data.get("errors") or [])]
    merge_failed = any(e.startswith("PR merge") for e in errors)
    return errors, merge_failed


def _rerecord_baseline_after_merge(repo: str, project_root) -> None:
    """Refresh the project's test baseline after a merge into develop (#3083).

    Skipped while any sprint in the project runs; never raises into the endpoint.
    """
    import logging as _logging

    try:
        from services.sprint_manager.baseline_recorder import schedule_post_merge_baseline
        from services.sprint_manager.commander_paths import discover_commander_dir

        schedule_post_merge_baseline(
            repo=repo, project_root=project_root,
            commander_dir=discover_commander_dir(project_root),
        )
    except Exception as exc:  # noqa: BLE001
        _logging.getLogger(__name__).warning("baseline re-record not scheduled for %s: %s", repo, exc)


def _update_summary_after_merge(repo: str, sprint_label: str, pr_url: str) -> str | None:
    """AC3 (#2958): record the merged state on the existing summary issue.

    Returns an error string (logged and surfaced as ``summary_error``), or None.
    """
    import logging as _logging
    from services.sprint_manager.dispatch_summary import update_summary_for_finish
    res = update_summary_for_finish(repo, sprint_label, f"Sprint PR merged into develop: {pr_url}")
    err = res.get("summary_error")
    if err:
        _logging.getLogger(__name__).warning("summary update failed for %s: %s", sprint_label, err)
    return err


@router.post("/api/sprints/{sprint_label}/complete-after-dispatch")
async def complete_after_dispatch_endpoint(
    sprint_label: str,
    body: CompleteAfterDispatchBody,
):
    """Merge the sprint PR opened by a green dispatch; optional UAT finish (#2357)."""
    from pathlib import Path

    import github_client
    from project_resolver import resolve_project_path as _project_root_path
    from services.sprint_manager.complete_after_dispatch import (
        complete_after_dispatch,
        default_pr_state,
        gate_pr,
    )

    project_root = Path(_project_root_path(body.project))
    preview = body.preview or body.dry_run

    def _merge_pr(url: str, repo: str) -> tuple[bool, str]:
        import subprocess

        merge_res = subprocess.run(
            ["gh", "pr", "merge", url, "--repo", repo, "--merge", "--delete-branch"],
            capture_output=True,
            text=True,
            check=False,
        )
        if merge_res.returncode != 0:
            return False, (
                merge_res.stderr.strip()
                or merge_res.stdout.strip()
                or "merge failed"
            )
        return True, "merged"

    async def _run_finish(sprint_pr_url: str, merge_pr: bool = True):
        from routers.sprint_finish import FinishSprintBody, finish_sprint_flat

        return await finish_sprint_flat(
            sprint_label,
            body.project,
            FinishSprintBody(
                confirmed=True,
                merge_pr=merge_pr,
                sprint_pr_url=sprint_pr_url,
            ),
        )

    # Service layer is sync; for uat_signoff we merge via finish in this coroutine
    # after the preview/lookup step so we stay on the FastAPI event loop.
    lookup = complete_after_dispatch(
        project_root=project_root,
        sprint_label=sprint_label,
        repo=body.project,
        preview=True,  # always lookup first without side effects
        uat_signoff=body.uat_signoff,
        list_uat_fn=lambda repo_name=None: github_client.list_open_uat_issues(
            repo_name=repo_name
        ),
        run_id=body.run_id,
    )
    if not lookup.get("ok"):
        raise HTTPException(
            status_code=409,
            detail=(
                f"No successful sprint→develop PR found for {sprint_label!r}. "
                "Dispatch must complete with status=done and sprint_pr_number set."
            ),
        )
    if preview:
        return lookup

    pr_url = lookup["sprint_pr"]["url"]

    # Idempotent + safe: verify PR open state and CI before merging (#2415).
    gate = gate_pr(pr_url, body.project, default_pr_state)
    if gate["ok"] and gate["already_merged"] and not body.uat_signoff:
        return {
            "preview": False, "ok": True, "merged": True, "uat_signoff": False,
            "already_merged": True,
            "sprint_pr": lookup["sprint_pr"],
            "uat_tickets": lookup.get("uat_tickets") or [],
            "detail": "already merged", "errors": [],
        }
    if not gate["ok"]:
        return {
            "preview": False, "ok": False, "merged": False,
            "uat_signoff": body.uat_signoff,
            "sprint_pr": lookup["sprint_pr"],
            "uat_tickets": lookup.get("uat_tickets") or [],
            "errors": gate["errors"],
        }
    if body.uat_signoff:
        merge_failed = False
        finish_errors: list[str] = []
        finish_result = None
        try:
            finish_result = await _run_finish(pr_url, merge_pr=not gate["already_merged"])
            finish_errors, merge_failed = _finish_errors(finish_result)
        except HTTPException as exc:
            # finish aborts before merging (409 merge_failed etc.): nothing merged.
            merge_failed = True
            finish_errors = [f"finish failed: {exc.detail}"]
        merged = not merge_failed
        if merged:
            _rerecord_baseline_after_merge(body.project, project_root)
        return {
            "preview": False,
            "ok": merged,
            "merged": merged,
            "uat_signoff": True,
            "sprint_pr": lookup["sprint_pr"],
            "uat_tickets": lookup.get("uat_tickets") or [],
            "finish_result": finish_result,
            "errors": finish_errors,
            # finish already updated the summary issue; just surface its result.
            "summary_error": _finish_summary_error(finish_result) if finish_result is not None else None,
        }

    ok, detail = _merge_pr(pr_url, body.project)
    summary_error = None
    if ok:
        summary_error = _update_summary_after_merge(body.project, sprint_label, pr_url)
        _rerecord_baseline_after_merge(body.project, project_root)
    return {
        "preview": False,
        "ok": ok,
        "merged": ok,
        "uat_signoff": False,
        "sprint_pr": lookup["sprint_pr"],
        "uat_tickets": lookup.get("uat_tickets") or [],
        "detail": detail,
        "errors": [] if ok else [detail],
        "summary_error": summary_error,
    }


@router.post("/api/sprints/plan-next")
def plan_next_sprint(body: PlanNextSprintBody):
    """Draft the next sprint from the active milestone's backlog (issue #861).

    Returns ``{status, created, ...}``. ``status`` is one of ``ok``,
    ``no_milestone``, ``empty`` (zero capacity / no eligible tickets), or
    ``conflict`` (a pending-sign-off draft already exists — re-submit with
    ``replace: true`` to discard and re-plan). No GitHub label is changed unless
    ``status == "ok"``.
    """
    if config.sprint_planning_disabled():
        raise HTTPException(404, detail="Sprint planning is disabled")
    result = sprints_service.plan_next_sprint(body.project, body.replace)
    invalidate_board(body.project)
    return result


@router.get("/api/sprints/pending-signoff")
def get_pending_signoff_sprints(project: str):
    """Labels of sprints in pending-sign-off state for a project (issue #861)."""
    if config.sprint_signoff_disabled():
        return {"labels": []}
    return sprints_service.pending_signoff_sprints(project)


@router.get("/api/sprints/running-all")
def get_all_running_sprints():
    return sprints_service.get_all_running_sprints()


@router.get("/api/sprints/{sprint_label}/preview-dag")
def get_sprint_preview_dag(sprint_label: str, project: str):
    """Read-only execution preview for a planned sprint (issue #809).

    Returns predicted dispatch levels, file conflicts, cycles, and the
    unestimated-ticket list using dag_builder over the sprint's cached tickets.
    Uses cached data only — adds zero GitHub API calls.
    """
    return sprints_service.preview_dag(sprint_label, project)


@router.get("/api/sprints/{sprint_label}/dag-order-preview")
def get_dag_order_preview(sprint_label: str, project: str):
    """Compute DAG-ordered ticket sequence without persisting (issue #1420).

    Returns:
      new_order — proposed ticket order following DAG topological levels
      diff      — human-readable lines describing each position change
      is_noop   — true when current plan already matches DAG order
      partial   — true when preview-dag has unestimated tickets
    """
    return sprints_service.dag_order_preview(sprint_label, project)
