"""Autopilot policy endpoints (#3011)."""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ValidationError

from services.sprint_manager.autopilot_policy import (
    build_policy,
    get_global_defaults,
    resolve_stop_at,
)

router = APIRouter()


class PolicyRequest(BaseModel):
    policy: dict[str, Any] = {}


def _field_errors(exc: ValidationError) -> list[dict]:
    return [
        {
            "field": ".".join(str(p) for p in e["loc"]),
            "message": e["msg"],
            "type": e["type"],
        }
        for e in exc.errors()
    ]


@router.get("/api/autopilot/defaults")
def autopilot_defaults():
    return get_global_defaults().model_dump()


@router.post("/api/autopilot/policy/validate")
def autopilot_validate_policy(body: PolicyRequest):
    """Merge overrides over global defaults and validate; 422 names bad fields."""
    try:
        policy = build_policy(body.policy)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=_field_errors(exc))
    return {
        "policy": policy.model_dump(),
        "stop_at_resolved": resolve_stop_at(policy.stop_at).isoformat(),
    }


# ── Runner wiring (#3012) ────────────────────────────────────────────────────

class AutopilotStartBody(BaseModel):
    # [{"project": "owner/repo", "sprints": ["sprint-1", ...] | "all_ready"}]
    projects: list[dict[str, Any]]
    policy: dict[str, Any] = {}


def _repo_root() -> Path:
    from .sprints import _commander_repo_root
    return _commander_repo_root()


def build_ops(project: str):
    """Production boundaries for one project's queue (run in its thread)."""
    import github_client
    from project_resolver import resolve_project_path, resolve_project_repo
    from services.sprint_manager.autopilot_runner import AutopilotOps
    from services.sprint_manager.dispatch_runner import (
        list_dispatch_runs, load_project_config, load_run, run_state,
    )
    from services.sprint_manager.overnight_runner import start_overnight
    from services.sprint_manager.ticket_retry import open_issue_numbers_for_label

    repo = resolve_project_repo(project)
    repo_root = _repo_root()

    def active_run() -> Optional[dict]:
        runs = list_dispatch_runs(repo_root, repo=repo)
        return runs[0] if runs else None

    def wait_run(run_id: str) -> dict:
        while True:
            data = load_run(run_id, repo_root) or {}
            if data.get("status") not in ("queued", "running"):
                failed = list(data.get("failed_tickets") or [])
                if data.get("status") == "interrupted":
                    # Restart mid-run: tickets that never finished (in-progress
                    # or still queued) must be reported, not dropped (#3045).
                    st = (run_state(run_id, repo_root) or {}).get("ticket_statuses") or []
                    for t in st:
                        if t["status"] in ("running", "queued") and t["issue"] not in failed:
                            failed.append(t["issue"])
                return {"ok": data.get("status") == "done" and not failed, "failed": failed}
            time.sleep(5)

    def readiness(sprint: str) -> dict:
        from .sprint_preflight import get_sprint_preflight
        pf = get_sprint_preflight(sprint, project)
        return {"ready": bool(pf.get("ok")) and not (pf.get("readiness") or {}).get("not_ready")
                and not (pf.get("warnings") or {}).get("missing_ac")
                and not (pf.get("warnings") or {}).get("unestimated")}

    def preflight_fix(sprint: str) -> dict:
        from .sprint_preflight import preflight_fix as pf

        async def _drain() -> bool:
            resp = await pf(sprint, project)
            ok = True
            async for chunk in resp.body_iterator:
                text = chunk.decode() if isinstance(chunk, bytes) else chunk
                if text.startswith("event: done") and '"errors": []' not in text:
                    ok = False
            return ok
        return {"ok": asyncio.run(_drain())}

    def open_tickets(sprint: str) -> list[int]:
        return open_issue_numbers_for_label(github_client, sprint, repo)

    def dispatch(sprint: str, tickets: list[int], on_run_created=None) -> dict:
        cwd = Path(resolve_project_path(project))
        # Same helper the HTTP dispatch endpoints use. Unlike them, a missing
        # sprint branch is fatal here: without it reviewer, documentor, sprint
        # guard, full-suite gate and sprint PR are all skipped.
        from services.sprint_manager.sprint_branch import ensure_sprint_branch
        try:
            sprint_branch = ensure_sprint_branch(sprint, repo, cwd=str(cwd)) if repo else None
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"sprint branch unavailable for {sprint}: {exc}") from exc
        if not sprint_branch:
            raise RuntimeError(f"sprint branch unavailable for {sprint}: no repo resolved")
        # Same active-run check as HTTP dispatch (#3044): never start a second
        # run on this project's clones.
        from .sprints import _reuse_or_refuse_active
        if _reuse_or_refuse_active(repo_root, sprint, repo) is not None:
            raise RuntimeError(f"a dispatch is already active for {repo}; not starting {sprint}")
        run = start_overnight(sprint, tickets, repo=repo, repo_root=repo_root, cwd=cwd,
                              sprint_branch=sprint_branch,
                              max_retries=0, config=load_project_config(cwd), started_by="autopilot", on_dispatch_created=on_run_created,
                              github_client=github_client, background=False)
        last = (run.dispatch_run_ids or [None])[-1]
        data = (load_run(last, repo_root) or {}) if last else {}
        failed = list(data.get("failed_tickets") or [])
        if not failed and run.last_failed_issue is not None:
            failed = [run.last_failed_issue]
        return {"run_id": last, "ok": run.status == "done" and not failed, "failed": failed}

    def stop_run(run_id: str, kill: bool) -> None:
        from services.sprint_manager import dispatch_runner as dr
        if kill:
            dr.request_stop(run_id, repo_root)  # flag + end the running step
        else:  # finish_current_step: flag only, honoured at the step boundary
            p = dr.stop_flag_path(run_id, repo_root)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(dr._now(), encoding="utf-8")

    def wrap_up(sprint: str, run_id: Optional[str] = None) -> dict:
        # Reviewer/documentor/PR run inside dispatch. Only the CURRENT run counts
        # (#3048): it must be done and have opened its own sprint PR, so an older
        # run's still-open PR can never stand in for a run that failed the gate.
        if not run_id:  # legacy direct call without a run (the runner always passes one)
            runs = list_dispatch_runs(repo_root, statuses=frozenset({"queued", "running", "paused", "done", "failed", "stopped"}), sprint_label=sprint, repo=repo)
            for d in runs:
                if d.get("sprint_branch") and d.get("sprint_pr_number") and not d.get("sprint_pr_error"):
                    return {"ok": True}
            err = next((d.get("sprint_pr_error") for d in runs if d.get("sprint_pr_error")), None)
            return {"ok": False, "reason": err or "no sprint branch/PR from dispatch (reviewer and gate did not run)"}
        data = load_run(run_id, repo_root) or {}
        err = data.get("sprint_pr_error")
        if data.get("status") == "done" and data.get("sprint_branch") and data.get("sprint_pr_number") and not err:
            return {"ok": True}
        return {"ok": False, "reason": err or f"run {run_id} did not open a sprint PR "
                f"(status={data.get('status') or 'unknown'}; reviewer and gate did not pass)"}

    def merge(sprint: str, run_id: Optional[str] = None) -> dict:
        from .sprints import CompleteAfterDispatchBody, complete_after_dispatch_endpoint
        try:
            res = asyncio.run(complete_after_dispatch_endpoint(
                sprint, CompleteAfterDispatchBody(project=project, uat_signoff=False, run_id=run_id)))
        except HTTPException:
            return {"ok": False}
        return {"ok": bool(res.get("ok")) if isinstance(res, dict) else False}

    def merged_tickets(sprint: str) -> list[int]:
        """Tickets that reached the sprint branch: the tester moved them to UAT."""
        num = int(sprint.rsplit("-", 1)[-1])
        issues = github_client.list_issues(num, repo_name=repo)
        return sorted(i["number"] for i in issues
                      if github_client.classify_issue(i) == "uat")

    def usage_pct() -> Optional[float]:
        from services.sprint_manager.overnight_queue import usage_pct as _pct
        from .usage import get_usage_summary
        return _pct(get_usage_summary("today"))

    def mark_pending_signoff(sprint: str) -> None:
        """Record the merged sprint as awaiting UAT (not the planner draft status). No UAT deploy,
        no sign-off: the operator does that in the morning."""
        import json
        from services.sprint_manager.sprint_planner import AWAITING_UAT_STATUS
        path = Path(resolve_project_path(project)) / ".commander" / "sprints" / f"{sprint}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {"label": sprint, "project": project}
        data["status"] = AWAITING_UAT_STATUS
        data["merged_by"] = "autopilot"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(path)

    return AutopilotOps(stop_run=stop_run, active_run=active_run, wait_run=wait_run, readiness=readiness,
                        preflight_fix=preflight_fix, open_tickets=open_tickets,
                        dispatch=dispatch, wrap_up=wrap_up, merge=merge,
                        merged_tickets=merged_tickets, usage_pct=usage_pct,
                        mark_pending_signoff=mark_pending_signoff)


def resume_on_startup() -> list[str]:
    """Called from the lifespan: continue runs a restart interrupted."""
    from services.sprint_manager import autopilot_runner as ar
    return ar.resume_interrupted(build_ops, repo_root=_repo_root())


def _project_boundaries(project: str):
    """Preview-side lookups for one project (read-only, mirror-backed)."""
    import github_client
    from project_resolver import resolve_project_repo
    repo = resolve_project_repo(project)

    def sprints() -> list[str]:
        return list(github_client.list_sprint_labels(repo_name=repo))

    def readiness(sprint: str) -> dict:
        from .sprint_preflight import get_sprint_preflight
        pf = get_sprint_preflight(sprint, project)
        w = pf.get("warnings") or {}
        nr = (pf.get("readiness") or {}).get("not_ready")
        if pf.get("ok") and not nr and not w.get("missing_ac") and not w.get("unestimated"):
            return {"ready": True}
        reason = ("not ready tickets" if nr else
                  "missing acceptance criteria" if w.get("missing_ac") else
                  "unestimated tickets" if w.get("unestimated") else "preflight failed")
        return {"ready": False, "reason": reason}

    def active() -> Optional[str]:
        from services.sprint_manager.dispatch_runner import list_dispatch_runs
        runs = list_dispatch_runs(_repo_root(), repo=repo)
        return runs[0].get("sprint_label") if runs else None

    def minutes(sprint: str) -> int:
        from services.sprint_manager.autopilot_view import sprint_minutes
        try:
            num = int(sprint.rsplit("-", 1)[-1])
            return sprint_minutes(github_client.list_issues(num, repo_name=repo))
        except Exception:
            return 0
    return sprints, readiness, active, minutes


def _validate_start(body: AutopilotStartBody):
    if not body.projects or not all(
            p.get("project") and (p.get("sprints") == "all_ready" or
                                  (isinstance(p.get("sprints"), list) and p["sprints"]))
            for p in body.projects):
        raise HTTPException(status_code=422, detail="each project needs a name and sprints")
    try:
        return build_policy(body.policy)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=_field_errors(exc))


def _preview(body: AutopilotStartBody) -> dict:
    from services.sprint_manager import autopilot_view as av
    b = {p["project"]: _project_boundaries(p["project"]) for p in body.projects}
    queues = av.preview_queues(
        body.projects,
        resolve_sprints=lambda pr: b[pr][0](),
        readiness=lambda pr, sp: b[pr][1](sp),
        active_sprint=lambda pr: b[pr][2](),
    )
    lanes = av.estimate_lanes(queues, lambda pr, sp: b[pr][3](sp))
    return {"queues": queues, **lanes}


@router.post("/api/autopilot/preview")
def autopilot_preview(body: AutopilotStartBody):
    """Dry run of POST /api/autopilot: readiness per sprint plus estimates, no writes."""
    _validate_start(body)
    return _preview(body)


def _project_key(project: str) -> str:
    from project_resolver import resolve_project_repo
    try:
        return resolve_project_repo(project) or project
    except Exception:  # noqa: BLE001
        return project


def _refuse_if_autopilot_active(projects: list[str]) -> None:
    """409 when an active autopilot run already covers any of these projects (#3044)."""
    from services.sprint_manager import autopilot_view as av
    wanted = {_project_key(p) for p in projects}
    for rec in av.list_runs(_repo_root()):
        if not av.is_active(rec):
            continue
        for p in rec.get("queues") or []:
            if _project_key(p.get("project", "")) in wanted:
                raise HTTPException(
                    status_code=409,
                    detail=f"autopilot run {rec.get('autopilot_id')} is already active "
                           f"for {p.get('project')}; stop it first")


@router.post("/api/autopilot")
def autopilot_start(body: AutopilotStartBody):
    """Start an autopilot run. Never started implicitly; no schedule field."""
    from services.sprint_manager import autopilot_runner as ar

    policy = _validate_start(body)
    prev = _preview(body)
    projects = []
    for q in prev["queues"]:
        runnable = [s["label"] for s in q["sprints"] if s["readiness"] != "excluded"]
        if runnable:
            projects.append({"project": q["project"], "sprints": runnable})
    if not projects:
        raise HTTPException(status_code=422, detail="no runnable sprints")
    _refuse_if_autopilot_active([p["project"] for p in projects])
    rec = ar.new_run_record(
        projects, policy.model_dump(),
        resolve_stop_at(policy.stop_at).isoformat())
    rec["est_end"] = prev["est_end"]
    ar.start_autopilot(rec, build_ops, repo_root=_repo_root())
    return {"autopilot_id": rec["autopilot_id"], "queues": prev["queues"],
            "est_end": prev["est_end"], "est_lanes": prev["est_lanes"]}


@router.get("/api/autopilot/active")
def autopilot_active():
    from services.sprint_manager import autopilot_view as av
    rec = av.active_run(_repo_root())
    return av.run_view(rec, _repo_root()) if rec else None


@router.get("/api/autopilot/latest")
def autopilot_latest():
    """The active run, else the most recent finished one."""
    from services.sprint_manager import autopilot_view as av
    rec = av.latest_run(_repo_root())
    return av.run_view(rec, _repo_root()) if rec else None


def _load_or_404(autopilot_id: str) -> dict:
    from services.sprint_manager import autopilot_runner as ar
    rec = ar.load_run(autopilot_id, _repo_root())
    if rec is None:
        raise HTTPException(status_code=404, detail=f"unknown autopilot run: {autopilot_id}")
    return rec


@router.get("/api/autopilot/{autopilot_id}")
def autopilot_get(autopilot_id: str):
    from services.sprint_manager import autopilot_view as av
    return av.run_view(_load_or_404(autopilot_id), _repo_root())


@router.get("/api/autopilot/{autopilot_id}/report")
def autopilot_report(autopilot_id: str):
    from services.sprint_manager import autopilot_view as av
    rec = _load_or_404(autopilot_id)
    return {"markdown": av.render_report(rec, _repo_root()),
            "json": av.run_view(rec, _repo_root())}


@router.get("/api/autopilot/{autopilot_id}/actions")
def autopilot_actions(autopilot_id: str, limit: int = 100, offset: int = 0):
    """The repair log (paged, oldest first so the newest is last)."""
    from services.sprint_manager.repair import audit
    rec = _load_or_404(autopilot_id)
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    rows = audit.list_actions(autopilot_id, limit=limit, offset=offset)
    if not rows and offset == 0 and audit.count_actions(autopilot_id) == 0:
        rows = rec.get("actions") or []  # runs recorded before the table existed
        return {"autopilot_id": autopilot_id, "actions": rows[offset:offset + limit],
                "total": len(rows), "limit": limit, "offset": offset}
    return {"autopilot_id": autopilot_id, "actions": rows,
            "total": audit.count_actions(autopilot_id), "limit": limit, "offset": offset}


@router.post("/api/repairs/{action_id}/undo")
def repair_undo(action_id: int):
    """Undo a reversible repair; 409 for non-undoable kinds, no-op if already undone."""
    from services.sprint_manager.repair import audit
    try:
        return audit.undo(action_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"unknown repair action: {action_id}")
    except audit.NotUndoable as exc:
        raise HTTPException(status_code=409, detail=f"repair kind {exc} is not undoable")
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/api/autopilot/{autopilot_id}/pause")
def autopilot_pause(autopilot_id: str):
    """Hold at the next sprint boundary until resumed."""
    from services.sprint_manager import autopilot_runner as ar
    _load_or_404(autopilot_id)
    ar.request_pause(autopilot_id, _repo_root())
    return {"autopilot_id": autopilot_id, "pause_requested": True}


@router.post("/api/autopilot/{autopilot_id}/resume")
def autopilot_resume(autopilot_id: str):
    """Resume an operator pause, or a run paused at usage_pause_pct."""
    from services.sprint_manager import autopilot_runner as ar
    root = _repo_root()
    rec = _load_or_404(autopilot_id)
    if ar.pause_requested(autopilot_id, root):
        ar.clear_pause(autopilot_id, root)
        return rec
    rec = ar.resume_paused(autopilot_id, build_ops, repo_root=root)
    if rec is None:
        raise HTTPException(status_code=409, detail="run is not paused")
    return rec


@router.post("/api/autopilot/{autopilot_id}/stop")
def autopilot_stop(autopilot_id: str):
    """Finish the current step, then end."""
    from services.sprint_manager import autopilot_runner as ar
    if not ar.request_stop(autopilot_id, _repo_root()):
        raise HTTPException(status_code=404, detail=f"unknown autopilot run: {autopilot_id}")
    ar.clear_pause(autopilot_id, _repo_root())  # a paused run must be able to stop
    return {"autopilot_id": autopilot_id, "stop_requested": True}
