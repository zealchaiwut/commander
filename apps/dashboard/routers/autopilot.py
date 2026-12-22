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
    projects: list[dict[str, Any]]  # [{"project": "owner/repo", "sprints": [...]}]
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
        list_dispatch_runs, load_project_config, load_run,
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

    def dispatch(sprint: str, tickets: list[int]) -> dict:
        cwd = Path(resolve_project_path(project))
        run = start_overnight(sprint, tickets, repo=repo, repo_root=repo_root, cwd=cwd,
                              max_retries=0, config=load_project_config(cwd),
                              github_client=github_client, background=False)
        last = (run.dispatch_run_ids or [None])[-1]
        data = (load_run(last, repo_root) or {}) if last else {}
        failed = list(data.get("failed_tickets") or [])
        if not failed and run.last_failed_issue is not None:
            failed = [run.last_failed_issue]
        return {"run_id": last, "ok": run.status == "done" and not failed, "failed": failed}

    def wrap_up(sprint: str) -> dict:
        return {"ok": True}  # reviewer/documentor/PR already run inside dispatch

    def merge(sprint: str) -> dict:
        from .sprints import CompleteAfterDispatchBody, complete_after_dispatch_endpoint
        res = asyncio.run(complete_after_dispatch_endpoint(
            sprint, CompleteAfterDispatchBody(project=project, uat_signoff=False)))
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
        """Add the merged sprint to the pending-signoff list. No UAT deploy,
        no sign-off: the operator does that in the morning."""
        import json
        from services.sprint_manager.sprint_planner import PENDING_SIGNOFF_STATUS
        path = Path(resolve_project_path(project)) / ".commander" / "sprints" / f"{sprint}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {"label": sprint, "project": project}
        data["status"] = PENDING_SIGNOFF_STATUS
        data["merged_by"] = "autopilot"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(path)

    return AutopilotOps(active_run=active_run, wait_run=wait_run, readiness=readiness,
                        preflight_fix=preflight_fix, open_tickets=open_tickets,
                        dispatch=dispatch, wrap_up=wrap_up, merge=merge,
                        merged_tickets=merged_tickets, usage_pct=usage_pct,
                        mark_pending_signoff=mark_pending_signoff)


def resume_on_startup() -> list[str]:
    """Called from the lifespan: continue runs a restart interrupted."""
    from services.sprint_manager import autopilot_runner as ar
    return ar.resume_interrupted(build_ops, repo_root=_repo_root())


@router.post("/api/autopilot")
def autopilot_start(body: AutopilotStartBody):
    """Start an autopilot run. Never started implicitly; no schedule field."""
    from services.sprint_manager import autopilot_runner as ar

    if not body.projects or not all(p.get("project") and p.get("sprints") for p in body.projects):
        raise HTTPException(status_code=422, detail="each project needs a name and sprints")
    try:
        policy = build_policy(body.policy)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=_field_errors(exc))
    rec = ar.new_run_record(
        body.projects, policy.model_dump(),
        resolve_stop_at(policy.stop_at).isoformat())
    ar.start_autopilot(rec, build_ops, repo_root=_repo_root())
    return rec


@router.get("/api/autopilot/{autopilot_id}")
def autopilot_get(autopilot_id: str):
    from services.sprint_manager import autopilot_runner as ar
    rec = ar.load_run(autopilot_id, _repo_root())
    if rec is None:
        raise HTTPException(status_code=404, detail=f"unknown autopilot run: {autopilot_id}")
    return rec


@router.post("/api/autopilot/{autopilot_id}/resume")
def autopilot_resume(autopilot_id: str):
    """Resume a run paused at usage_pause_pct."""
    from services.sprint_manager import autopilot_runner as ar
    rec = ar.resume_paused(autopilot_id, build_ops, repo_root=_repo_root())
    if rec is None:
        raise HTTPException(status_code=409, detail="run is not paused")
    return rec


@router.post("/api/autopilot/{autopilot_id}/stop")
def autopilot_stop(autopilot_id: str):
    from services.sprint_manager import autopilot_runner as ar
    if not ar.request_stop(autopilot_id, _repo_root()):
        raise HTTPException(status_code=404, detail=f"unknown autopilot run: {autopilot_id}")
    return {"autopilot_id": autopilot_id, "stop_requested": True}
