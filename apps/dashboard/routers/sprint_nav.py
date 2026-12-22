"""Sprint nav route handlers extracted from server.py (issue #1267).

Routes owned by this module:
  GET /api/sprint-nav-status   — GitHub-backed sprint status for nav-bar pill
  GET /api/sprint-progress     — Unified sprint progress (live + persisted + GitHub)
  GET /api/sprint-nav-summary  — Sprint summary issue body (on-demand)

Helper functions moved from server.py:
  _gh_graphql_reset_seconds()
  _gh_error()
  _settled_done_from_columns()
  _sprint_progress_file_path()
  _persist_sprint_progress()

Functions that remain in server.py and are accessed via deferred _server() import:
  _finished_sprint_summaries()
  _all_sprints_running()
  _sprint_statuses (dict)
  _project_root_path()
  _commander_dir()
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException

_DASHBOARD_ROOT = Path(__file__).resolve().parent.parent
_REPO_ROOT = _DASHBOARD_ROOT.parent.parent
_SERVICES_ROOT = _REPO_ROOT / "services" / "sprint_manager"
for _p in (str(_DASHBOARD_ROOT), str(_SERVICES_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import github_client  # noqa: E402

router = APIRouter(tags=["sprint_nav"])


def _server():
    """Deferred import of the monolith — safe at request time, avoids circular import."""
    import server  # noqa: PLC0415
    return server


# ── helpers ───────────────────────────────────────────────────────────────────

def _gh_graphql_reset_seconds() -> Optional[int]:
    """Seconds until the GitHub GraphQL budget resets, or None.

    Queries the rate_limit endpoint, which is REST (core) and does not itself
    count against any limit, so it is safe to call on an error path.
    """
    try:
        import time as _t
        r = subprocess.run(
            ["gh", "api", "rate_limit", "--jq", ".resources.graphql.reset"],
            capture_output=True, text=True, timeout=5,
        )
        if r.returncode == 0 and r.stdout.strip():
            return max(0, int(r.stdout.strip()) - int(_t.time()))
    except Exception:
        pass
    return None


def _gh_error(e: subprocess.CalledProcessError) -> HTTPException:
    detail = e.stderr.strip() if e.stderr else str(e)
    # Map a GitHub rate-limit failure to a clean 429 with a reset countdown, so
    # callers (e.g. the Sprint Mgmt board) can say "rate limit, retry in Ns"
    # instead of a generic failure. Refills hourly.
    if "rate limit" in detail.lower():
        reset_in = _gh_graphql_reset_seconds()
        msg = "GitHub API rate limit reached."
        if reset_in:
            msg += f" Retry in ~{reset_in // 60}m {reset_in % 60}s."
        else:
            msg += " It refills hourly; retry shortly."
        return HTTPException(status_code=429, detail=msg)
    return HTTPException(status_code=502, detail=detail)


def _settled_done_from_columns(total: int, columns: dict) -> int:
    """Canonical GitHub-derived "done" = settled work past SIT
    (uat + done + needs-rework) = total minus the not-yet-settled columns
    (backlog + in-progress + sit).

    Single source of the GitHub-side count: mirrors the frontend
    ``_snavSettledDone()`` and the live tier's ``done+skipped+failed`` so the nav
    pill, sidebar badge, and board running badge can never disagree. The old
    ``done + uat`` formula undercounted needs-rework tickets; ``total - backlog``
    (frontend) overcounted by treating in-progress + SIT as done.
    """
    columns = columns or {}
    return max(0, (total or 0) - (columns.get("backlog") or 0)
               - (columns.get("in-progress") or 0) - (columns.get("sit") or 0))


def _sprint_progress_file_path(project: str) -> Optional[Path]:
    """Return the path to the persisted sprint-progress JSON file for a project."""
    if not project:
        return None
    srv = _server()
    project_root = srv._project_root_path(project)
    return srv._commander_dir(project_root) / "runtime" / "sprint-progress.json"


_PROGRESS_CACHE_MAX_AGE_SECONDS = 180


def _is_progress_cache_fresh(cached: dict) -> bool:
    """True if a persisted sprint-progress entry is young enough to trust (issue #1866).

    Missing/unparseable ``fetched_at`` is treated as stale (fail closed) so a
    malformed or pre-#1866 cache entry doesn't get trusted indefinitely.
    """
    fetched_at = cached.get("fetched_at")
    if not fetched_at:
        return False
    try:
        ts = datetime.fromisoformat(fetched_at)
    except ValueError:
        return False
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - ts).total_seconds()
    return 0 <= age < _PROGRESS_CACHE_MAX_AGE_SECONDS


def _persist_sprint_progress(project: str, data: dict) -> None:
    """Write sprint progress data atomically to .commander/runtime/sprint-progress.json."""
    path = _sprint_progress_file_path(project)
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(str(tmp), str(path))
    except OSError:
        pass


def _active_run_sprint_labels(repo_name: Optional[str]) -> set[str]:
    """Sprint labels with a queued/running dispatch run (local files, no GitHub).

    The "Sprint N Executive Summary" issue is created before any ticket runs,
    so its existence alone must not mark a sprint finished.
    """
    try:
        from routers.sprints import _commander_repo_root  # noqa: PLC0415
        from services.sprint_manager.dispatch_runner import list_dispatch_runs  # noqa: PLC0415
        repo = github_client.get_repo_for_operation(repo_name)
        runs = list_dispatch_runs(_commander_repo_root(), repo=repo)
    except Exception:
        return set()
    return {r["sprint_label"] for r in runs if r.get("sprint_label")}


# ── routes ────────────────────────────────────────────────────────────────────

@router.get("/api/sprint-nav-status")
def get_sprint_nav_status(repo: str = ""):
    """GitHub-backed sprint status for the nav-bar pill.

    Read-only and derived entirely from GitHub labels/issues, so it works on a
    machine that is NOT running the sprint (the runner's local state.json/PID
    files are never shared cross-machine). Cached 30s via github_client.

    A sprint is "finished" when its "Sprint N Executive Summary" issue exists
    (label ``sprint-summary``) and it has no active dispatch run (the summary
    is created before tickets run); otherwise it is "running" and progress is
    inferred from each ticket's workflow column.
    """
    repo_name = repo or None
    try:
        sprint_nums = github_client.list_sprints(repo_name=repo_name)
    except subprocess.CalledProcessError as e:
        raise _gh_error(e)
    if not sprint_nums:
        return {"has_sprint": False}

    # Current sprint = sprint with active work (in-progress/SIT/UAT) if any,
    # otherwise the highest-numbered sprint that has issues.
    # This ensures a running sprint takes precedence over a higher-numbered
    # planned sprint that only has backlog tickets.
    all_sprint_issues: dict[int, list[dict]] = {}
    sprint_nums_set = set(sprint_nums)
    grouped = github_client.group_issues_by_sprint(repo_name=repo_name)
    if grouped is not None:
        # Mirror path: O(n) single pass vs N × O(n) per-sprint scans
        all_sprint_issues = {n: issues for n, issues in grouped.items() if n in sprint_nums_set}
    else:
        # Mirror not available: fetch all sprints concurrently rather than sequentially
        with ThreadPoolExecutor(max_workers=min(10, len(sprint_nums))) as pool:
            futures = {n: pool.submit(github_client.list_issues, n, repo_name) for n in sprint_nums}
            for n, fut in futures.items():
                try:
                    issues = fut.result()
                except subprocess.CalledProcessError:
                    continue
                if issues:
                    all_sprint_issues[n] = issues

    if not all_sprint_issues:
        return {"has_sprint": False}

    # Fetch finished summaries once — used both to skip finished sprints when
    # picking "current" and to populate the panel summary link below.
    finished_summaries = _server()._finished_sprint_summaries(repo_name)
    # A summary issue exists from the start of a run; a sprint with an active
    # dispatch run is running regardless.
    _running = _active_run_sprint_labels(repo_name)
    if _running:
        finished_summaries = {k: v for k, v in finished_summaries.items() if k not in _running}

    _ACTIVE_COLS = {"in-progress", "sit", "uat", "needs-rework"}
    current = None
    raw_issues: list[dict] = []
    # Prefer the lowest-numbered UNFINISHED sprint that has active (non-backlog) work.
    # Skipping finished sprints prevents a higher-numbered running sprint from being
    # eclipsed by a lower-numbered sprint whose only remaining work is UAT sign-off.
    for n in sorted(all_sprint_issues.keys()):
        if f"sprint-{n}" in finished_summaries:
            continue  # sprint already finished — skip when looking for running sprint
        issues = all_sprint_issues[n]
        if any(i.get("column") in _ACTIVE_COLS for i in issues):
            current = n
            raw_issues = issues
            break
    # Fall back to highest-numbered sprint with any issues (covers finished-only state)
    if current is None:
        current = max(all_sprint_issues.keys())
        raw_issues = all_sprint_issues[current]

    # The "Sprint N Executive Summary" issue may carry sprint-N label in addition
    # to sprint-summary. Strip any sprint-summary / docs issues so they don't
    # inflate ticket counts.
    _NON_WORK_LABELS = {"sprint-summary", "docs", "documentation"}
    work_issues = [
        i for i in raw_issues
        if not _NON_WORK_LABELS & {lbl.get("name", "") for lbl in i.get("labels", [])}
    ]
    summary_issue = finished_summaries.get(f"sprint-{current}")

    columns = {"backlog": 0, "in-progress": 0, "sit": 0, "uat": 0, "done": 0, "needs-rework": 0}
    for i in work_issues:
        col = i.get("column", "backlog")
        columns[col] = columns.get(col, 0) + 1

    return {
        "has_sprint": True,
        "repo": github_client.get_repo_for_operation(repo_name),
        "sprint": current,
        "state": "finished" if summary_issue else "running",
        "total": len(work_issues),
        "done": columns["done"],
        "uat": columns["uat"],
        "columns": columns,
        "summary_issue": summary_issue,
    }


@router.get("/api/sprint-progress")
def get_sprint_progress(project: str = "", repo: str = ""):
    """Unified sprint progress endpoint — single source of truth for all three pill components.

    Priority:
    1. In-memory live status from sprint_manager (most recent, pushed via POST /api/sprint-status)
    2. Persisted JSON file (survives server restart)
    3. GitHub-backed fallback via sprint-nav-status logic

    Persists the result to .commander/runtime/sprint-progress.json so the UI
    can re-hydrate from disk when the server restarts or live data is not yet
    available.
    """

    key_project = project or repo or ""

    srv = _server()

    # ── 1. Try live in-memory status ─────────────────────────────────────────
    running = srv._all_sprints_running()
    if key_project:
        running = [r for r in running if r["project"] == key_project]

    for r in running:
        key = (r["project"], r["sprint_label"])
        status = srv._sprint_statuses.get(key, {})
        issues = status.get("issues", [])
        if not issues:
            # Disk fallback: sprint_manager writes <label>-state.json regardless
            # of which port it posts to. Read the FULL sub-label state (e.g.
            # sprint-67.1-state.json) so the pill reflects the running sub-sprint
            # and its live progress instead of a GitHub-derived base guess (the
            # pill showed "S71 0/11" while 67.1 ran — same gap #950 fixed for /live).
            try:
                _sp = (srv._commander_dir(srv._project_root_path(r["project"]))
                       / "sprints" / f"{r['sprint_label']}-state.json")
                if _sp.exists():
                    _disk = json.loads(_sp.read_text(encoding="utf-8"))
                    issues = _disk.get("issues", [])
                    if issues and status.get("sprint_number") is None:
                        status = {**status, "sprint_number": _disk.get("sprint_number")}
            except Exception:
                pass
        if not issues:
            continue
        sprint_number = status.get("sprint_number")
        if sprint_number is None:
            label = r["sprint_label"]
            m = re.search(r"\d+", label)
            sprint_number = int(m.group()) if m else 0

        # Numerator follows the done+uat convention (CLAUDE.md): a ticket counts
        # once it is merged/skipped OR its tester has passed (reached UAT/gate).
        # agent_status "tester_done" = tester finished and handed to gates,
        # "completed" = merged. Without these a tester-passed-but-unmerged ticket
        # stayed `pending` and the live pill undercounted (showed 2/4 not 3/4).
        done = sum(
            1 for i in issues
            if i.get("status") in ("done", "skipped", "failed")
            or i.get("agent_status") in ("tester_done", "completed")
        )
        total = len(issues)

        result = {
            "has_sprint": True,
            "sprint_label": r["sprint_label"],
            "sprint": sprint_number,
            "done": done,
            "total": total,
            "run_state": "running",
            "source": "live",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
        _persist_sprint_progress(key_project, result)
        return result

    # ── 2. Try persisted file ────────────────────────────────────────────────
    # Only trusted while fresh (issue #1866) — once a project goes idle (no
    # sprint_manager running to refresh tier 1), an unbounded-age cache here
    # would serve a frozen snapshot forever, long after the sprint it
    # describes actually finished on GitHub.
    progress_path = _sprint_progress_file_path(key_project)
    if progress_path and progress_path.exists():
        try:
            cached = json.loads(progress_path.read_text(encoding="utf-8"))
            if cached.get("has_sprint") and _is_progress_cache_fresh(cached):
                return cached
        except (OSError, json.JSONDecodeError):
            pass

    # ── 3. GitHub fallback ───────────────────────────────────────────────────
    try:
        gh_data = get_sprint_nav_status(repo=repo or (project or ""))
    except Exception:
        return {"has_sprint": False}

    if not gh_data.get("has_sprint"):
        return {"has_sprint": False}

    gh_state = gh_data.get("state", "running")
    if gh_state == "finished":
        # A completed sprint has no "in-progress" work to show — remove the
        # pill entirely rather than freeze it on a stale "running" snapshot
        # (issue #1866). _persist_sprint_progress writes this too, so tier 2's
        # has_sprint guard skips it on the next read instead of re-serving it.
        result = {"has_sprint": False, "fetched_at": datetime.now(timezone.utc).isoformat()}
        _persist_sprint_progress(key_project, result)
        return result

    sprint_num = gh_data.get("sprint", 0)
    gh_total = gh_data.get("total") or 0
    gh_done = _settled_done_from_columns(gh_total, gh_data.get("columns", {}))

    result = {
        "has_sprint": True,
        "sprint_label": f"sprint-{sprint_num}",
        "sprint": sprint_num,
        "done": gh_done,
        "total": gh_total,
        "run_state": gh_state,
        "columns": gh_data.get("columns", {}),
        "source": "github",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    _persist_sprint_progress(key_project, result)
    return result


@router.get("/api/sprint-nav-summary")
def get_sprint_nav_summary(number: int, repo: str = ""):
    """Return a sprint-summary issue's markdown body (GitHub-backed), fetched on
    demand when the user opens the nav panel."""
    repo_name = repo or None
    try:
        issue = github_client.get_issue(number, repo_name=repo_name)
    except subprocess.CalledProcessError as e:
        raise _gh_error(e)
    return {
        "number": issue.get("number"),
        "title": issue.get("title"),
        "url": issue.get("url"),
        "body": issue.get("body") or "",
    }
