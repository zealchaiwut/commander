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

from fastapi import APIRouter

_DASHBOARD_ROOT = Path(__file__).resolve().parent.parent
if str(_DASHBOARD_ROOT) not in sys.path:
    sys.path.insert(0, str(_DASHBOARD_ROOT))

import github_client  # noqa: E402
import projects as projects_module  # noqa: E402
from home_service import _project_identity  # noqa: E402

from routers.mirror_staleness import add_stale  # noqa: E402

router = APIRouter(tags=["sidebar"])

from routers.overview import collect_attention_rows as _collect_attention_rows  # noqa: E402
from routers.overview import router as _overview_router  # noqa: E402

router.include_router(_overview_router)  # /api/overview/attention (#2494)

_BASE_SPRINT_RE = re.compile(r"^sprint-(\d+)$")
_ATTENTION_LABELS = {"needs-rework", "UAT"}


def _server():
    import server  # noqa: PLC0415
    return server


def _attention_count(issues: list[dict]) -> int:
    n = 0
    for i in issues:
        if i.get("state", "open") != "open":
            continue
        if _ATTENTION_LABELS & {lbl.get("name") for lbl in i.get("labels", [])}:
            n += 1
    return n


def _progress(repo: str, label: str) -> dict | None:
    """Return {done, total} for a base sprint label, else None. UAT counts as done."""
    m = _BASE_SPRINT_RE.match(label or "")
    if not m:
        return None
    # Mirror only (issue #2850): github_client.list_issues falls back to a live
    # `gh issue list` when the mirror is empty, which stalls this polled endpoint.
    try:
        import db  # noqa: PLC0415
        rows = db.get_mirrored_issues(repo)
    except Exception:
        return None
    issues = [
        {"column": github_client.classify_issue(i), **i} for i in rows
        if label in {(lbl.get("name") if isinstance(lbl, dict) else lbl) for lbl in i.get("labels", [])}
    ]
    work = [
        i for i in issues
        if not {"sprint-summary", "docs", "documentation"}
        & {lbl.get("name", "") for lbl in i.get("labels", [])}
    ]
    done = sum(1 for i in work if i.get("column") in ("done", "uat"))
    return {"done": done, "total": len(work)}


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


def _local_projects() -> list[dict]:
    """Project list from local state only: no git/gh, no file writes (#2850).

    projects.json if present, else TRACKED_REPOS, else repos the mirror has synced.
    """
    import json, os  # noqa: PLC0415
    try:
        if projects_module.PROJECTS_FILE.exists():
            return json.loads(projects_module.PROJECTS_FILE.read_text())
    except Exception:
        pass
    repos = [r.strip() for r in os.environ.get("TRACKED_REPOS", "").split(",") if r.strip()]
    if not repos:
        from .mirror_staleness import all_project_repos  # noqa: PLC0415
        repos = all_project_repos()
    return [{"repo": r, "name": r.split("/")[-1].replace("-", " ").title(),
             "icon": "ti-folder", "color": projects_module._CYCLE[i % len(projects_module._CYCLE)],
             "active_sprints": {}} for i, r in enumerate(repos)]


@router.get("/api/sidebar")
def get_sidebar():
    srv = _server()
    projs = _local_projects()
    try:
        running = srv._merge_dispatch_running(srv._all_sprints_running())
    except Exception:
        running = []

    out_projects: list[dict] = []
    try:
        attention = len(_collect_attention_rows())  # same source as the Overview list
    except Exception:
        attention = 0
    uat_repos = _uat_pending_repos(projs)
    for proj in projs:
        repo = proj["repo"]
        slug = repo.split("/")[-1]
        ident = _project_identity(repo, proj, slug)
        entry: dict = {
            "name": ident["name"], "slug": slug, "repo": repo,
            "color": ident["color"], "sprint_running": None,
            "status": "idle", "uat_sprint": None,
        }
        r0 = next((r for r in running if r.get("project") == repo), None)
        if r0:
            label = r0["sprint_label"]
            entry["sprint_running"] = {"label": label, "progress": _progress(repo, label)}
            entry["status"] = "running"
        elif repo in uat_repos:
            entry["status"] = "uat-pending"
        out_projects.append(entry)

    return add_stale({"attention_count": attention, "projects": out_projects},
                     [p["repo"] for p in projs])
