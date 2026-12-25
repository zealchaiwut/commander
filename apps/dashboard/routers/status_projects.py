"""Per-project running / needs-attention status for GET /api/status (issue #2700).

Reads only local state — the issues mirror, the sprints table and dispatch run
files — so the call never touches GitHub.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path
from typing import Optional

from fastapi import HTTPException

_DASHBOARD_ROOT = Path(__file__).resolve().parent.parent
if str(_DASHBOARD_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_DASHBOARD_ROOT))

_FAILED_LABELS = {"failed", "sit-failed", "needs-rework", "need-rework", "tester-rejected"}
_NEEDS_HUMAN_LABELS = {"needs-human", "needs_human", "blocked"}
_ACTIVE = {"queued", "running", "paused"}


def _labels(issue: dict) -> set[str]:
    out: set[str] = set()
    for lbl in issue.get("labels") or []:
        name = lbl.get("name") if isinstance(lbl, dict) else lbl
        if name:
            out.add(str(name).lower())
    return out


def _failure_reasons(repo: str, project_root: Path) -> dict[int, str]:
    """Latest failed-step detail per issue from the project's dispatch runs."""
    from services.sprint_manager.dispatch_runner import list_dispatch_runs  # noqa: PLC0415

    runs = list_dispatch_runs(project_root, statuses=None, repo=repo)
    runs.sort(key=lambda r: r.get("started_at") or "")
    reasons: dict[int, str] = {}
    for run in runs:
        for o in run.get("outcomes") or []:
            if not o.get("ok") and o.get("issue"):
                reasons[o["issue"]] = o.get("detail") or f"{o.get('step')} failed"
    return reasons


def _color_of(repo: str) -> str:
    """The project's one colour, from the same source as the sidebar (#3108)."""
    from home_service import _project_identity  # noqa: PLC0415
    import projects as _projects  # noqa: PLC0415
    proj = next((p for p in _projects.load_projects() if p.get("repo") == repo), {})
    return _project_identity(repo, proj, repo.split("/")[-1])["color"]


def _sprint_failures(repo: str, project_root: Path) -> list[dict]:
    """Sprint-level (wrap-up) failures, one per sprint — newest run wins (#2994)."""
    from services.sprint_manager.dispatch_runner import list_dispatch_runs  # noqa: PLC0415

    runs = list_dispatch_runs(project_root, statuses=frozenset({"failed"}), repo=repo)
    runs.sort(key=lambda r: r.get("started_at") or "")
    latest: dict[str, dict] = {}
    for run in runs:
        latest[run.get("sprint_label")] = run
    out = []
    for label, run in latest.items():
        sf = run.get("sprint_failure")
        if sf:
            out.append({"issue": None, "kind": "sprint", "sprint": label,
                        "run_id": run.get("run_id"), "step": sf.get("step"),
                        "title": sf.get("message"), "reason": sf.get("message"),
                        "log_path": sf.get("log_path")})
    return out


def _running(repo: str, project_root: Path) -> Optional[dict]:
    from routers.brief_service import _elapsed_since  # noqa: PLC0415
    from services.sprint_manager.dispatch_runner import (  # noqa: PLC0415
        _dispatch_counts, list_dispatch_runs)

    runs = list_dispatch_runs(project_root, statuses=_ACTIVE, repo=repo)
    if not runs:
        return None
    runs.sort(key=lambda r: r.get("started_at") or "", reverse=True)
    run = runs[0]
    from services.sprint_manager import sprint_view  # noqa: PLC0415
    done, failed, remaining = _dispatch_counts(run)
    try:  # status from the shared sprint view (#2991)
        view = sprint_view.build_sprint_view(
            run.get("sprint_label"), repo, issues=[],
            live=[{"sprint_label": run.get("sprint_label"), "project": repo}], runs=[run])
        view_status = "running" if view["running"] else run.get("status")
    except Exception:
        view_status = run.get("status")
    is_running = 1 if run.get("current_issue") is not None and run.get("status") == "running" else 0
    return {
        "label": run.get("sprint_label"),
        "run_id": run.get("run_id"),
        "kind": "dispatch",
        "status": view_status,
        "done": done,
        "failed": failed,
        "running": is_running,
        "queued": max(0, remaining - is_running),
        "current_issue": run.get("current_issue"),
        "current_step": run.get("current_step"),
        "elapsed": _elapsed_since(run.get("started_at")),
        "total": done + failed + remaining,
        "step_elapsed": _elapsed_since(run.get("step_started_at")),
        "current_title": _issue_title(repo, run.get("current_issue")),
    }


def _issue_title(repo: str, number) -> str:
    """Mirror-backed ticket title ('' when unknown). Local only."""
    if number is None:
        return ""
    try:
        import db  # noqa: PLC0415
        for i in db.get_mirrored_issues(repo, state="open"):
            if i.get("number") == number:
                return i.get("title", "")
    except Exception:
        pass
    return ""


def _uat_sprints(issues: list[dict]) -> list[dict]:
    """Sprints whose every open ticket sits at UAT (ready to sign off)."""
    by: dict[str, list[bool]] = {}
    for i in issues:
        names = _labels(i)
        for n in names:
            if n.startswith("sprint-") and "sprint-summary" not in names:
                by.setdefault(n, []).append("uat" in names)
    return [{"label": k} for k, v in sorted(by.items()) if v and all(v)]


def _uat_sprints_viewed(repo: str, open_issues: list[dict]) -> list[dict]:
    """UAT sprints, each annotated from the shared sprint view (#2991)."""
    from services.sprint_manager import sprint_view  # noqa: PLC0415
    out = []
    for s in _uat_sprints(open_issues):
        try:
            v = sprint_view.build_sprint_view(s["label"], repo, issues=open_issues, runs=[])
            s = {**s, "status": v["status"], "ticket_count": len(v["tickets"])}
        except Exception:
            pass
        out.append(s)
    return out


def _stalled_runs(repo: str, project_root: Path) -> list[dict]:
    """Runs ended as stalled or crashed (issue #2702)."""
    from services.sprint_manager.dispatch_runner import list_dispatch_runs  # noqa: PLC0415

    out = []
    for run in list_dispatch_runs(project_root, statuses=frozenset({"failed", "stopped"}), repo=repo):
        reason = run.get("stop_reason")
        if reason in ("stalled", "crashed"):
            out.append({"run_id": run.get("run_id"), "label": run.get("sprint_label"),
                        "stop_reason": reason, "step": run.get("failed_step"),
                        "issue": run.get("failed_issue")})
    return out


def _needs_attention(repo: str, project_root: Path) -> dict:
    import db  # noqa: PLC0415
    from routers import brief_service as bs  # noqa: PLC0415

    slug = repo.split("/")[-1]
    reasons = _failure_reasons(repo, project_root)
    failed, waiting_uat, needs_human = [], [], []
    open_issues = db.get_mirrored_issues(repo, state="open")
    for issue in open_issues:
        names = _labels(issue)
        entry = {"issue": issue.get("number"), "title": issue.get("title", "")}
        if names & _NEEDS_HUMAN_LABELS:
            needs_human.append(entry)
        elif names & _FAILED_LABELS:
            failed.append({**entry, "reason": reasons.get(entry["issue"])
                           or ", ".join(sorted(names & _FAILED_LABELS))})
        elif "uat" in names:
            waiting_uat.append(entry)
    stalled = _stalled_runs(repo, project_root)
    failed.extend(_sprint_failures(repo, project_root))
    import github_client  # noqa: PLC0415
    # Only sprints whose branch PR is open, unmerged and ahead of develop (#2969).
    ready = [{"label": s.get("label")}
             for s in bs._sprints_in_state(db, {"ready_to_merge"}, repo, slug)
             if github_client.sprint_ready_to_merge(s.get("label"), repo)]
    drafts = [{"label": s.get("label"), "state": s.get("state")}
              for s in bs._sprints_in_state(db, {"draft", "planning"}, repo, slug)
              if not bs._sprint_goal(repo, slug, s.get("label")).strip()]

    def key(e: dict) -> int:
        return e.get("issue") or 0

    try:  # the one shared count every surface reads (#2904)
        from routers import counts_service  # noqa: PLC0415
        count = counts_service.needs_attention_count(repo)
    except Exception:
        count = None
    return {
        "count": count,
        "failed": sorted(failed, key=key),
        "stalled": stalled,
        "ready_to_merge": ready,
        "waiting_uat": sorted(waiting_uat, key=key),
        "needs_human": sorted(needs_human, key=key),
        "not_ready_drafts": drafts,
        "uat_sprints": _uat_sprints_viewed(repo, open_issues),
    }


def _optional_sections(app) -> dict:
    """usage / ICA slots, present only when their capability is registered."""
    from routers.system_service import registered_capabilities  # noqa: PLC0415

    caps = set(registered_capabilities(app))
    out: dict = {}
    if "usage_summary" in caps:
        from routers.usage import get_usage_summary  # noqa: PLC0415
        out["usage"] = get_usage_summary()
    if "llm_slots" in caps:
        from services.sprint_manager import llm_slots  # noqa: PLC0415
        out["ica_slots"] = llm_slots.snapshot()
    return out


def build_projects_status(app, project: Optional[str] = None) -> dict:
    """``{"projects": [...], [usage], [ica_slots]}``; 404 on an unknown project."""
    import projects as _projects  # noqa: PLC0415
    from project_resolver import _match_project, resolve_project_path  # noqa: PLC0415

    if project is not None:
        repo = _match_project(project).get("repo", "")  # 404 on unknown project
        entries = [(repo, resolve_project_path(project))]
    else:
        entries = []
        for p in _projects.load_projects():
            repo = p.get("repo", "")
            if not repo:
                continue
            try:
                entries.append((repo, resolve_project_path(repo)))
            except HTTPException:
                continue
    body: dict = {"projects": [
        {"project": r, "color": _color_of(r), "running": _running(r, root),
         "needs_attention": _needs_attention(r, root)}
        for r, root in entries
    ]}
    body.update(_optional_sections(app))
    return body
