"""Service logic for the system router (extracted from server.py, issue #794).

These endpoints surface process/build metadata that the monolith computes at
startup (`_GIT_SHA`, `_GIT_BRANCH`, `_BUILD_TIMESTAMP`, `_GH_AUTH_STATUS`).
That state lives in and is mutated by ``server.py``, so the service reads it
back through a deferred import at request time — keeping a single source of
truth and avoiding the import-time circular dependency (``server.py`` imports
this package while mounting routers).
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path

from fastapi.responses import JSONResponse

# server.py is a top-level module on the dashboard path; make sure it resolves.
_DASHBOARD_ROOT = Path(__file__).resolve().parent.parent
if str(_DASHBOARD_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_DASHBOARD_ROOT))


def _server():
    """Deferred import of the monolith — safe at request time."""
    import server  # noqa: PLC0415 — intentional late import (see module docstring)
    return server


# Capability name -> (HTTP method, route path template) (issue #2698).
CAPABILITY_ROUTES: dict[str, tuple[str, str]] = {
    "runs": ("GET", "/api/sprints/{sprint_label}/runs"),
    "status": ("GET", "/api/status"),
    "events": ("GET", "/api/events"),
    "dispatch_log": ("GET", "/api/sprints/dispatch/{run_id}/events"),
    "retry_child": ("POST", "/api/sprints/{sprint_label}/retry-child"),
    "usage_summary": ("GET", "/api/usage/summary"),
    "llm_slots": ("GET", "/api/llm/slots"),
    "overnight_queue": ("POST", "/api/sprints/{sprint_label}/overnight"),
}

_VALID_ENVS = ("prd", "uat", "dev")


def resolve_env(raw: str | None) -> str:
    """Map a raw environment value to prd/uat/dev; anything else is dev."""
    value = (raw or "").strip().lower()
    return value if value in _VALID_ENVS else "dev"


def iter_route_keys(routes, prefix: str = ""):
    """Yield (METHOD, full_path) for every route, descending into included routers.

    Newer FastAPI wraps ``include_router`` results in lazy objects that expose
    ``original_router`` + ``include_context`` instead of ``path``.
    """
    for r in routes:
        path = getattr(r, "path", None)
        if path is not None:
            for m in getattr(r, "methods", None) or ():
                yield (m, prefix + path)
            continue
        inner = getattr(r, "original_router", None)
        if inner is not None:
            ctx = getattr(r, "include_context", None)
            sub = prefix + (getattr(ctx, "prefix", "") or "")
            yield from iter_route_keys(inner.routes, sub)
        elif getattr(r, "routes", None):
            yield from iter_route_keys(r.routes, prefix)


def registered_capabilities(app) -> list[str]:
    """Capabilities whose (method, path) route is registered on ``app``."""
    routes = set(iter_route_keys(app.routes))
    return [
        name for name, (method, path) in CAPABILITY_ROUTES.items()
        if (method, path) in routes
    ]


def get_version(app=None) -> JSONResponse:
    """Return build identity and capabilities for the running process.

    Pure in-memory: no DB, git or LLM access at request time (issue #2698).
    """
    import os  # noqa: PLC0415
    srv = _server()
    app = app if app is not None else srv.app
    from .mirror_staleness import add_stale, all_project_repos  # noqa: PLC0415
    return JSONResponse(
        content=add_stale({
            "sha": srv._GIT_SHA or "unknown",
            "branch": srv._GIT_BRANCH or "unknown",
            "env": resolve_env(os.environ.get("ENVIRONMENT")),
            "started_at": srv._STARTED_AT,
            "capabilities": registered_capabilities(app),
        }, all_project_repos()),
        headers={"Cache-Control": "no-cache, must-revalidate"},
    )


def get_gh_auth_status() -> JSONResponse:
    """Return live GitHub CLI auth preflight (re-checked each request)."""
    srv = _server()
    srv._check_gh_auth()
    return JSONResponse(
        content=srv._GH_AUTH_STATUS,
        headers={"Cache-Control": "no-cache, must-revalidate"},
    )


def start_gh_auth_login() -> JSONResponse:
    from routers import gh_auth_service as gas

    return JSONResponse(content=gas.start_login())


def get_gh_auth_login_status() -> JSONResponse:
    from routers import gh_auth_service as gas

    body = gas.get_login_status()
    if body.get("done") and body.get("ok"):
        gas.refresh_server_gh_auth()
    return JSONResponse(
        content=body,
        headers={"Cache-Control": "no-cache, must-revalidate"},
    )


def send_gh_auth_input(payload: dict) -> JSONResponse:
    from routers import gh_auth_service as gas

    text = payload.get("text", "\n")
    if text is None:
        text = "\n"
    return JSONResponse(content=gas.send_input(str(text)))


def cancel_gh_auth_login() -> JSONResponse:
    from routers import gh_auth_service as gas

    return JSONResponse(content=gas.cancel_login())


def gh_auth_login_with_token(payload: dict) -> JSONResponse:
    from routers import gh_auth_service as gas

    body = gas.login_with_token(payload.get("token", ""))
    if body.get("ok"):
        gas.refresh_server_gh_auth()
    return JSONResponse(content=body)


def get_diagnostics_page():
    """Serve the system diagnostics page (issue #230)."""
    from routers.pages import _serve_html, _STATIC_DIR  # noqa: PLC0415
    return _serve_html(_STATIC_DIR / "diagnostics.html")


# ── Issue #1247: health, environment, repo/config, github/labels ──────────────

def _baseline_regens() -> list:
    """Baseline regens currently running (issue #2514)."""
    try:
        from services.sprint_manager.merge_baseline import active_baseline_regens
        return active_baseline_regens()
    except Exception:
        return []


def _auth_status() -> str:
    from routers.auth import auth_status  # noqa: PLC0415
    return auth_status()


def _backup_health() -> dict:
    """Off-box backup flag for /api/health (computed per request; env-only, cheap)."""
    try:
        import backup  # noqa: PLC0415
        offbox = bool(backup.off_box_backup_configured())
    except Exception:
        offbox = False
    out: dict = {"offbox": offbox}
    if not offbox:
        out["warning"] = (
            "No off-box DB backup configured (set COMMANDER_BACKUP_REPO); "
            "local backups do not survive loss of this disk."
        )
    return out


async def check_health() -> "JSONResponse":
    """Run the full health check and return a cached JSONResponse.

    Business logic (collectors, cache, helpers) lives in server.py; this
    function delegates entirely via the deferred import so the monolith
    remains the single source of truth for those globals.
    """
    import asyncio
    import time
    from datetime import datetime, timezone

    srv = _server()
    now = time.monotonic()

    if srv._health_cache is not None:
        ts, cached = srv._health_cache
        if now - ts < srv._HEALTH_CACHE_TTL:
            return JSONResponse(content={**cached, "auth": _auth_status(), "backup": _backup_health()}, status_code=200)

    checked_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    loop = asyncio.get_event_loop()

    try:
        results = await asyncio.wait_for(
            asyncio.gather(
                loop.run_in_executor(None, srv._health_collect_gh_auth_scopes),
                loop.run_in_executor(None, srv._health_collect_disk),
                loop.run_in_executor(None, srv._health_collect_sprints),
                loop.run_in_executor(None, srv._health_collect_orphan_pids),
                loop.run_in_executor(None, srv._health_collect_recent_dispatches),
                return_exceptions=True,
            ),
            timeout=5.0,
        )
    except asyncio.TimeoutError:
        results = [None, None, None, None, None]

    def _safe(r):
        return None if isinstance(r, Exception) else r

    gh_auth = _safe(results[0])
    disk = _safe(results[1])
    sprints = _safe(results[2])
    orphan_pids = _safe(results[3])
    recent_dispatches = _safe(results[4])

    status = srv._compute_health_status(gh_auth, disk, orphan_pids, recent_dispatches)

    import time as _time
    response = {
        "status": status,
        "uptime_seconds": int(_time.monotonic() - srv._start_time),
        "gh_auth_scopes": gh_auth,
        "disk": disk,
        "sprints": sprints,
        "orphan_pids": orphan_pids,
        "orphans_removed": srv._orphans_removed_total,
        "recent_dispatches": recent_dispatches,
        "baseline_regens": _baseline_regens(),
        "checked_at": checked_at,
    }
    srv._health_cache = (now, response)
    return JSONResponse(content={**response, "auth": _auth_status(), "backup": _backup_health()}, status_code=200)


def get_environment() -> dict:
    """Return the current runtime environment (prd or uat) and feature flags."""
    import config  # noqa: PLC0415
    srv = _server()
    return {"environment": srv.ENVIRONMENT, "features": config.commander_features()}


def get_repo_config():
    """Return repo configuration from github_client."""
    import github_client
    from fastapi import HTTPException
    try:
        return github_client.repo_config()
    except ValueError as e:
        raise HTTPException(400, detail=str(e))


def list_github_labels(repo: "str | None" = None):
    """Return all GitHub labels for the repo (cached 30 s)."""
    import github_client
    from fastapi import HTTPException
    srv = _server()
    try:
        return github_client.list_labels(repo_name=repo)
    except Exception as e:
        import subprocess
        if isinstance(e, subprocess.CalledProcessError):
            raise srv._gh_error(e)
        raise HTTPException(400, detail=str(e))


def create_github_label(name: str, color: str, description: str, repo: "str | None"):
    """Create a new GitHub label and return the updated label list."""
    import github_client
    from fastapi import HTTPException
    srv = _server()
    name = name.strip()
    if not name:
        raise HTTPException(400, detail="Label name is required.")
    try:
        github_client.create_label(name, color, description=description, repo_name=repo)
        return github_client.list_labels(repo_name=repo)
    except Exception as e:
        import subprocess
        if isinstance(e, subprocess.CalledProcessError):
            raise srv._gh_error(e)
        raise HTTPException(400, detail=str(e))
