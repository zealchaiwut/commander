"""Generalized status endpoint (GET /api/status) for monitoring clients.

A domain-grouped, LOCAL-ONLY snapshot of commander's state — polled every ~10s
by a Stream Deck and, later, a monitoring board. Makes ZERO GitHub API calls;
all assembly lives in ``status_service``. New endpoints belong here in
``routers/``, never in ``server.py`` (COMMANDER_GATE_MONOLITH).

Thin sub-resources return the matching slice of the same snapshot:
  GET /api/status/sprints  -> the sprints array
  GET /api/status/health   -> the health object
  GET /api/status/queue    -> the queue object
"""
from __future__ import annotations

from typing import Optional

from fastapi import Depends, APIRouter, Request
from github_client import require_local_only as _require_local_only

from .mirror_staleness import add_stale, all_project_repos
from . import status_projects, status_service

router = APIRouter(tags=["status"])


@router.get("/api/status", dependencies=[Depends(_require_local_only)])
def get_status(request: Request, project: Optional[str] = None) -> dict:
    """Full domain-grouped status snapshot. Local sources only.

    Also carries per-project ``running`` / ``needs_attention`` under
    ``projects`` (issue #2700); ``?project=`` narrows that list and 404s on an
    unknown project. The existing deck keys are unchanged.
    """
    import snapshot_cache  # noqa: PLC0415

    def _load() -> dict:
        extra = status_projects.build_projects_status(request.app, project)
        snap = {**status_service.build_status(), **extra}
        snap["overnight_queue"] = _active_overnight_queue()
        _attach_autopilot(snap.get("projects"))
        snap["autopilot"] = _global_autopilot()
        return add_stale(snap, all_project_repos())

    return snapshot_cache.serve(("status", project), _load)


def _attach_autopilot(projects) -> None:
    """Add ``autopilot`` (position x/y, stop time) to each project entry; never raises (#3014)."""
    try:
        from services.sprint_manager.autopilot_view import project_summary
        from .sprints import _commander_repo_root
        summary = project_summary(_commander_repo_root())
        for p in projects or []:
            p["autopilot"] = summary.get(p.get("project") or p.get("repo"))
    except Exception:
        pass


def _global_autopilot() -> Optional[dict]:
    """Run-level autopilot summary for the sidebar entry; never raises."""
    try:
        from services.sprint_manager.autopilot_view import global_summary
        from .sprints import _commander_repo_root
        return global_summary(_commander_repo_root())
    except Exception:
        return None


def _active_overnight_queue() -> Optional[dict]:
    """Active overnight queue {id, completed, total} or None; never raises (#2706)."""
    try:
        from services.sprint_manager.overnight_queue_service import active_queue_summary
        from .sprints import _commander_repo_root
        return active_queue_summary(_commander_repo_root())
    except Exception:
        return None


@router.get("/api/status/sprints")
def get_status_sprints() -> list[dict]:
    """Per-project sprint state slice (running / failed / completed / idle)."""
    return status_service.sprints()


@router.get("/api/status/health")
def get_status_health() -> dict:
    """Health slice: watchdog/heartbeat + (future) github rate-limit telemetry."""
    return status_service.health()


@router.get("/api/status/queue")
def get_status_queue() -> dict:
    """Queue slice: uat_pending / backlog (mirror) + errors_today (events)."""
    return status_service.queue()
