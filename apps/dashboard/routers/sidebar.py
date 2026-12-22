"""GET /api/sidebar — data for the persistent left sidebar shell (issue #2492).

Returns every project plus, per project, the running sprint (label + progress,
only when one is really running) and a global needs-attention count.

Needs attention = open tickets that are failed (``needs-rework``) or waiting
for the operator's UAT sign-off (``UAT``), across all projects.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from fastapi import Depends, APIRouter
from github_client import require_local_only as _require_local_only

_DASHBOARD_ROOT = Path(__file__).resolve().parent.parent
if str(_DASHBOARD_ROOT) not in sys.path:
    sys.path.insert(0, str(_DASHBOARD_ROOT))

import github_client  # noqa: E402
import projects as projects_module  # noqa: E402
from home_service import _project_identity  # noqa: E402

from routers.mirror_staleness import add_stale, last_synced_at  # noqa: E402
from routers import counts_service  # noqa: E402

router = APIRouter(tags=["sidebar"])

from routers.overview import collect_attention_rows as _collect_attention_rows  # noqa: E402
from routers.overview import router as _overview_router  # noqa: E402

router.include_router(_overview_router)  # /api/overview/attention (#2494)

_BASE_SPRINT_RE = re.compile(r"^sprint-(\d+)$")
_ATTENTION_LABELS = {"needs-rework", "UAT"}


def _server():
    import server  # noqa: PLC0415
    return server


def _progress(repo: str, label: str) -> dict | None:
    """Return {done, total} for a base sprint label, else None. UAT counts as done."""
    if not _BASE_SPRINT_RE.match(label or ""):
        return None
    # Mirror only (issue #2850): github_client.list_issues falls back to a live
    # `gh issue list` when the mirror is empty, which stalls this polled endpoint.
    try:
        import db  # noqa: PLC0415
        rows = db.get_mirrored_issues(repo)
    except Exception:
        return None
    return counts_service.sprint_progress(rows, label)  # same helper as Overview (#2856)


def _sprint_view_running(label: str, repo: str, live: list[dict]) -> bool:
    """Running status comes from the shared sprint view (#2991)."""
    from services.sprint_manager import sprint_view  # noqa: PLC0415
    try:
        return sprint_view.build_sprint_view(label, repo, issues=[], live=live, runs=[])["running"]
    except Exception:
        return True


def _uat_pending_repos(projs: list[dict]) -> set[str]:
    """Repos with an open UAT-labelled ticket, read from the local issues mirror (no GH calls)."""
    import db  # noqa: PLC0415
    out: set[str] = set()
    for proj in projs:
        try:
            issues = db.get_mirrored_issues(proj["repo"])
        except Exception:
            continue
        if _ATTENTION_LABELS - {"needs-rework"} & {
                lbl.get("name") if isinstance(lbl, dict) else lbl
                for i in issues if i.get("state", "open") == "open" for lbl in i.get("labels", [])}:
            out.add(proj["repo"])
    return out


@router.get("/api/sidebar", dependencies=[Depends(_require_local_only)])
def get_sidebar():
    import snapshot_cache  # noqa: PLC0415
    return snapshot_cache.serve(("sidebar",), _build_sidebar)


def _build_sidebar():
    srv = _server()
    projs = projects_module.load_projects()
    try:
        running = srv._merge_dispatch_running(srv._all_sprints_running())  # same live source as the resolver (#2852)
    except Exception:
        running = []

    out_projects: list[dict] = []
    try:
        counts = counts_service.attention_counts(_collect_attention_rows())  # Overview list source
    except Exception:
        counts = {"total": 0, "by_repo": {}}
    attention = counts["total"]
    uat_repos = _uat_pending_repos(projs)
    try:
        from services.sprint_manager.autopilot_view import project_summary  # noqa: PLC0415
        from .sprints import _commander_repo_root  # noqa: PLC0415
        from services.sprint_manager.autopilot_view import global_summary  # noqa: PLC0415
        ap = project_summary(_commander_repo_root())
        ap_global = global_summary(_commander_repo_root())
    except Exception:
        ap, ap_global = {}, None
    for proj in projs:
        repo = proj["repo"]
        slug = repo.split("/")[-1]
        ident = _project_identity(repo, proj, slug)
        entry: dict = {
            "name": ident["name"], "slug": slug, "repo": repo,
            "color": ident["color"], "sprint_running": None,
            "status": "idle", "uat_sprint": None,
            "needs_attention_count": counts["by_repo"].get(repo, 0),
            "last_synced_at": last_synced_at(repo),
            "autopilot": ap.get(repo),
        }
        r0 = next((r for r in running if r.get("project") == repo), None)
        if r0 and _sprint_view_running(r0["sprint_label"], repo, running):
            label = r0["sprint_label"]
            entry["sprint_running"] = {"label": label, "progress": _progress(repo, label)}
            entry["status"] = "running"
        elif repo in uat_repos:
            entry["status"] = "uat-pending"
        out_projects.append(entry)

    return add_stale({"attention_count": attention, "projects": out_projects, "autopilot": ap_global},
                     [p["repo"] for p in projs])
