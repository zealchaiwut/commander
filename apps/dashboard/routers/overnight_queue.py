"""Overnight queue API (#2706): create / status / stop / morning report.

Thin HTTP layer over ``services.sprint_manager.overnight_queue_service`` and the
#2705 engine. Real side effects are wired in ``_build_ops``; tests patch it.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Optional, Union

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, field_validator

from services.sprint_manager import overnight_queue as oq
from services.sprint_manager import overnight_queue_service as svc

router = APIRouter(tags=["overnight-queue"])


def _repo_root() -> Path:
    from .sprints import _commander_repo_root
    return _commander_repo_root()


class OvernightQueueBody(BaseModel):
    project: str
    sprints: Union[list[str], str]
    signoff: bool = False
    stop_after: Optional[str] = None
    max_child_retries: int = svc.DEFAULT_MAX_CHILD_RETRIES

    @field_validator("project")
    @classmethod
    def _project(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("project is required")
        return v

    @field_validator("sprints")
    @classmethod
    def _sprints(cls, v):
        if isinstance(v, str):
            if v != svc.ALL_READY:
                raise ValueError('sprints must be a list or "all_ready"')
        elif not v:
            raise ValueError("sprints must not be empty")
        return v

    @field_validator("stop_after")
    @classmethod
    def _stop_after(cls, v):
        return svc.validate_stop_after(v)

    @field_validator("max_child_retries")
    @classmethod
    def _retries(cls, v: int) -> int:
        if v < 0:
            raise ValueError("max_child_retries must be >= 0")
        return v


def _resolve_all_ready(project: str) -> list[str]:
    """Sprints in the project that are ready right now (preflight ok, open work)."""
    import github_client
    from project_resolver import resolve_project_repo
    from .sprint_preflight import get_sprint_preflight
    from services.sprint_manager.ticket_retry import open_issue_numbers_for_label

    repo = resolve_project_repo(project)
    ready: list[str] = []
    for label in github_client.list_sprint_labels(repo_name=repo):
        if "." in label:  # child sprints are the queue's own business
            continue
        try:
            if not open_issue_numbers_for_label(github_client, label, repo):
                continue
            pf = get_sprint_preflight(label, project)
            if pf.get("ok") and not (pf.get("readiness") or {}).get("not_ready"):
                ready.append(label)
        except Exception:
            continue
    return ready


def _build_ops(project: str, signoff: bool) -> oq.QueueOps:
    """Production boundaries; each runs in the queue's background thread."""
    import github_client
    from project_resolver import resolve_project_path, resolve_project_repo
    from services.sprint_manager.dispatch_runner import load_project_config
    from services.sprint_manager.overnight_runner import start_overnight

    repo = resolve_project_repo(project)
    repo_root = _repo_root()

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

    def babysit(sprint: str, tickets=None) -> dict:
        cwd = Path(resolve_project_path(project))
        cfg = load_project_config(cwd)
        nums = list(tickets) if tickets else svc_open(sprint)
        run = start_overnight(sprint, nums, repo=repo, repo_root=repo_root, cwd=cwd,
                              max_retries=0, config=cfg, github_client=github_client,
                              background=False)
        failed = [] if run.status == "done" else (
            [run.last_failed_issue] if run.last_failed_issue is not None else [])
        return {"ok": run.status == "done", "tickets": nums, "failed": failed}

    def svc_open(sprint: str) -> list[int]:
        from services.sprint_manager.ticket_retry import open_issue_numbers_for_label
        return open_issue_numbers_for_label(github_client, sprint, repo)

    def create_child(parent: str, tickets: list[int]) -> str:
        from . import sprints_service
        return sprints_service.retry_child(parent, project, tickets, "ticket", None)["child_label"]

    def complete(sprint: str, uat_signoff: bool) -> dict:
        from .sprints import CompleteAfterDispatchBody, complete_after_dispatch_endpoint
        res = asyncio.run(complete_after_dispatch_endpoint(
            sprint, CompleteAfterDispatchBody(project=project, uat_signoff=uat_signoff)))
        merged = 1 if isinstance(res, dict) and res.get("merged") else 0
        return {"ok": bool(res.get("ok")) if isinstance(res, dict) else False, "merged": merged}

    def label_needs_human(ticket: int) -> None:
        github_client.update_labels(ticket, add=[oq.NEEDS_HUMAN_LABEL], remove=[], repo_name=repo)

    return oq.QueueOps(preflight_fix=preflight_fix, babysit=babysit, create_child=create_child,
                       complete=complete, label_needs_human=label_needs_human)


def _usage(since: str = "") -> dict:
    try:
        import db
        with db.get_conn() as conn:
            r = conn.execute("SELECT COALESCE(SUM(input_tokens),0) i, COALESCE(SUM(output_tokens),0) o, "
                             "COALESCE(SUM(duration_seconds),0) d FROM agent_runs WHERE started_at >= ?",
                             (since,)).fetchone()
        return {"input_tokens": r["i"], "output_tokens": r["o"], "duration_s": r["d"] or None}
    except Exception:
        return {}


def _utc_since(iso: Optional[str]) -> str:
    from datetime import datetime, timezone
    try:
        return datetime.fromisoformat(iso).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    except Exception:
        return ""


@router.post("/api/overnight-queue")
def create_overnight_queue(body: OvernightQueueBody) -> dict:
    sprints = _resolve_all_ready(body.project) if body.sprints == svc.ALL_READY else list(body.sprints)
    if not sprints:
        raise HTTPException(status_code=422, detail="no ready sprints to queue")
    ops = _build_ops(body.project, body.signoff)
    rec = svc.create_queue(
        project=body.project, sprints=sprints, signoff=body.signoff,
        stop_after=body.stop_after, max_child_retries=body.max_child_retries,
        repo_root=_repo_root(), ops=ops)
    return {"queue_id": rec["queue_id"]}


def _get_or_404(queue_id: str) -> dict:
    rec = svc.load_queue(queue_id, _repo_root())
    if rec is None:
        raise HTTPException(status_code=404, detail=f"unknown overnight queue: {queue_id}")
    return rec


@router.get("/api/overnight-queue/{queue_id}")
def get_overnight_queue(queue_id: str) -> dict:
    return svc.queue_view(_get_or_404(queue_id), _repo_root())


@router.post("/api/overnight-queue/{queue_id}/stop")
def stop_overnight_queue(queue_id: str) -> dict:
    _get_or_404(queue_id)
    return svc.stop_queue(queue_id, _repo_root())


@router.get("/api/overnight-queue/{queue_id}/report")
def overnight_queue_report(queue_id: str) -> PlainTextResponse:
    rec = _get_or_404(queue_id)
    view = svc.queue_view(rec, _repo_root())
    return PlainTextResponse(svc.render_report(view, usage=_usage(_utc_since(rec.get("created_at")))),
                             media_type="text/markdown")
