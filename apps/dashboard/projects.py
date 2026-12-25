"""
Project aggregation layer.
Loads projects.json (auto-creates from TRACKED_REPOS if missing),
fetches GitHub data per project, and computes ETA / progress / agent metrics.
"""
import json
import os
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

import db
import github_client
import project_colors

# Base directory for commander worktrees (can be overridden via env var for testing)
_COMMANDER_BASE = Path(os.environ.get("COMMANDER_BASE", Path.home() / "commander"))

PROJECTS_FILE = Path(__file__).parent / "projects.json"
SPRINT_RE = re.compile(r"^sprint-(\d+)$")

COLOR_HEX = {
    "blue":   "#3b82f6",
    "purple": "#6366f1",
    "green":  "#16a34a",
    "amber":  "#d97706",
    "red":    "#dc2626",
    "pink":   "#ec4899",
    "cyan":   "#0891b2",
    "gray":   "#6b7280",
}
_CYCLE = ["blue", "purple", "green", "amber", "pink", "cyan"]


def _sprint_duration() -> int:
    return int(os.environ.get("SPRINT_DURATION_DAYS", "14"))


# ── project config ─────────────────────────────────────────────────────────────

def load_projects() -> list[dict]:
    if PROJECTS_FILE.exists():
        return json.loads(PROJECTS_FILE.read_text())

    tracked = os.environ.get("TRACKED_REPOS", "").strip()
    repos = [r.strip() for r in tracked.split(",") if r.strip()]
    if not repos:
        try:
            repos = [github_client.repo()]
        except ValueError:
            if github_client.local_only.get():
                # Pure-local request: use repos the mirror has synced; never write the file.
                try:
                    with db.get_conn() as conn:
                        db._create_sync_state_table(conn)
                        rows = conn.execute(
                            "SELECT key FROM sync_state WHERE key LIKE 'issues:%'").fetchall()
                    return [{"repo": r["key"][7:], "name": r["key"][7:].split("/")[-1].replace("-", " ").title(),
                             "icon": "ti-folder", "color": project_colors.PALETTE[i % len(project_colors.PALETTE)], "active_sprints": {}}
                            for i, r in enumerate(rows) if r["key"][7:]]
                except Exception:
                    return []
            return []

    projects = []
    for i, repo in enumerate(repos):
        name = repo.split("/")[-1].replace("-", " ").title()
        projects.append({
            "repo": repo,
            "name": name,
            "icon": "ti-folder",
            "color": project_colors.next_free([p["color"] for p in projects]),
            "color_v2": True,
            "active_sprints": {},
        })

    PROJECTS_FILE.write_text(json.dumps(projects, indent=2))
    return projects


_ENV_SEED_3109 = {
    "lookout": ("Lookout", "/Users/zeal-server/dev/lookout/uat"),
    "viral-radar": ("Viral Radar", "/Users/zeal-server/dev/viral-radar/uat"),
}


def migrate_3109_display_projects() -> bool:
    """One-time startup update (#3109): make sure Lookout and Viral Radar are
    registered with their uat folder so Overview > Environments can show them.

    projects.json is not in git, so this runs in code. It only adds what is
    missing and never overwrites an existing name/environments value.
    Returns True when the file was changed.
    """
    if not PROJECTS_FILE.exists():
        return False
    projects = json.loads(PROJECTS_FILE.read_text())
    changed = False
    for slug, (name, uat_dir) in _ENV_SEED_3109.items():
        proj = next((p for p in projects if p.get("repo", "").endswith("/" + slug)), None)
        if proj is None:
            projects.append({"repo": f"zealchaiwut/{slug}", "name": name, "icon": "ti-folder",
                             "color": "gray", "active_sprints": {}, "tracked": True,
                             "environments": {"uat": uat_dir}})
            changed = True
            continue
        envs = proj.setdefault("environments", {})
        if "uat" not in envs:
            envs["uat"] = uat_dir
            changed = True
    if changed:
        PROJECTS_FILE.write_text(json.dumps(projects, indent=2))
    return changed


def _color_hex(proj: dict) -> str:
    return project_colors.to_hex(proj.get("color", "gray"))


def migrate_colors() -> bool:
    """Startup one-time update: one colour per project, in projects.json and any
    per-project settings override (#3108). Safe to run every start."""
    if not PROJECTS_FILE.exists():
        return False
    projects = json.loads(PROJECTS_FILE.read_text())
    pending = [p for p in projects if not p.get("color_v2")]
    if not project_colors.migrate(projects):
        return False
    PROJECTS_FILE.write_text(json.dumps(projects, indent=2))
    try:  # a settings override would otherwise keep the old colour on screen
        import services.sprint_manager.settings_repo as repo_s  # noqa: PLC0415
        from services.sprint_manager.settings_schema import APP_CONFIG_KEY  # noqa: PLC0415
        for p in pending:
            cur = repo_s.get_setting_scoped("project", APP_CONFIG_KEY, project=p["repo"])
            if isinstance(cur, dict) and cur.get("color"):
                repo_s.set_setting("project", APP_CONFIG_KEY, {**cur, "color": p["color"]}, project=p["repo"])
    except Exception:
        pass
    return True


def _repo_id(repo: str) -> str:
    return repo.replace("/", "-")


# ── ETA calculation ────────────────────────────────────────────────────────────

def _compute_eta(issues: list[dict], sprint_info: Optional[dict]) -> dict:
    duration = _sprint_duration()

    if not sprint_info or not sprint_info.get("started_at"):
        return {"value": "TBD", "sub": "awaiting kickoff", "status": "idle"}

    started = date.fromisoformat(sprint_info["started_at"])
    end     = started + timedelta(days=duration)
    today   = date.today()
    elapsed = (today - started).days

    open_issues   = [i for i in issues if i.get("state") == "open"]
    closed_issues = [i for i in issues if i.get("state") == "closed"]

    if today > end:
        late = (today - end).days
        return {"value": f"{late}d late", "sub": "overdue", "status": "late"}

    # closure rate
    if elapsed >= 7:
        cutoff = (today - timedelta(days=7)).isoformat()
        recent = [i for i in closed_issues if (i.get("updatedAt") or "")[:10] >= cutoff[:10]]
        rate = len(recent) / 7.0
    else:
        rate = len(closed_issues) / max(elapsed, 1)

    remaining  = len(open_issues)
    days_left  = (end - today).days
    pct_time   = elapsed / duration if duration else 0

    has_blocker = any(
        any(l["name"] == "blocked" for l in i.get("labels", []))
        for i in open_issues
    )
    if has_blocker:
        return {"value": "TBD", "sub": "blocked", "status": "late"}

    if remaining == 0:
        return {"value": "done", "sub": "all closed", "status": "good"}

    if rate == 0:
        return {"value": "TBD", "sub": "no velocity", "status": "idle"}

    days_needed = remaining / rate
    if days_needed < 1:
        val = f"~{max(1, int(days_needed * 24))}h"
    else:
        val = f"~{int(days_needed)}d"

    if days_needed <= days_left:
        if days_needed < days_left * 0.5:
            sub, status = "ahead of schedule", "good"
        elif pct_time >= 0.8:
            sub, status = "watch closely", "warning"
        else:
            sub, status = "on track", "good"
    else:
        sub, status = "at risk", "warning"

    return {"value": val, "sub": sub, "status": status}


def _bar_status(sprint_info: Optional[dict], eta_status: str) -> str:
    if not sprint_info:
        return "idle"
    if eta_status == "late":
        return "late"
    started  = date.fromisoformat(sprint_info["started_at"])
    elapsed  = (date.today() - started).days
    pct_time = elapsed / _sprint_duration()
    return "warning" if pct_time >= 0.8 else "good"


def _compute_progress(issues: list[dict]) -> dict:
    total  = len(issues)
    closed = sum(1 for i in issues if i.get("state") == "closed")
    pct    = round(closed / total * 100) if total else 0
    return {"closed": closed, "total": total, "pct": pct}


# ── agent mapping ─────────────────────────────────────────────────────────────

def _agent_repo(agent: dict) -> str:
    """Extract the repo/folder identifier from the agent name.

    New format: "role·repo·branch·#short" — use the repo field (index 1).
    Old format: plain basename — fall back to working_dir matching.
    """
    parts = (agent.get("name") or "").split("·")
    if len(parts) == 4:
        return parts[1].lower()
    return (agent.get("working_dir") or "").rstrip("/").split("/")[-1].lower()


def _project_agents(proj: dict, agents: list[dict]) -> list[dict]:
    repo_name = proj["repo"].split("/")[-1].lower()
    return [a for a in agents if _agent_repo(a) == repo_name]


# ── ticket status ─────────────────────────────────────────────────────────────

def _ticket_status(issue: dict) -> str:
    labels = {l["name"] for l in issue.get("labels", [])}
    if "blocked" in labels:    return "blocked"
    if "UAT" in labels:        return "UAT"
    if "SIT" in labels:        return "SIT"
    if "in-progress" in labels: return "in-progress"
    return "backlog"


def _ticket_sprint_label(issue: dict) -> Optional[str]:
    """Return the sprint-N label name (e.g. 'sprint-6') if present, else None."""
    for label in issue.get("labels", []):
        if re.fullmatch(r"sprint-\d+", label["name"]):
            return label["name"]
    return None


# ── Token cost helpers ─────────────────────────────────────────────────────────

_INPUT_COST_PER_M  = 3.0   # USD per million input tokens (Claude Sonnet)
_OUTPUT_COST_PER_M = 15.0  # USD per million output tokens (Claude Sonnet)


def _cost_usd(input_tokens: int, output_tokens: int) -> float:
    return round(
        (input_tokens * _INPUT_COST_PER_M + output_tokens * _OUTPUT_COST_PER_M) / 1_000_000,
        2,
    )


# ── port detection helpers (issue #62) ────────────────────────────────────────

def _read_runtime_port(worktree_path: Path) -> Optional[int]:
    """Read <worktree>/.commander/runtime/port and return the port as int, or None.

    AC-9: Returns None when the file does not exist (non-server project).
    """
    port_file = worktree_path / ".commander" / "runtime" / "port"
    if not port_file.exists():
        return None
    try:
        return int(port_file.read_text(encoding="utf-8").strip())
    except (ValueError, OSError):
        return None


def _worktree_path_for_repo(repo: str) -> Optional[Path]:
    """Guess the coder worktree path for a given repo.

    Looks for the most recently written .commander/runtime/port across
    known worktree names (work-coder, coder) under COMMANDER_BASE.
    Returns the first matching worktree directory that contains the runtime
    port file, or None.

    The worktree layout expected:
        ~/commander/work-coder/.commander/runtime/port
        ~/commander/coder/.commander/runtime/port
    """
    repo_slug = repo.split("/")[-1].lower()
    candidates = [
        _COMMANDER_BASE / "work-coder",
        _COMMANDER_BASE / "coder",
        _COMMANDER_BASE / f"work-{repo_slug}",
        _COMMANDER_BASE / repo_slug,
    ]
    for candidate in candidates:
        port_file = candidate / ".commander" / "runtime" / "port"
        if port_file.exists():
            return candidate
    return None


# ── public API ────────────────────────────────────────────────────────────────

def _find_all_projects_jsons() -> list[Path]:
    """Return all projects.json paths in this and sibling dashboard clones.

    Looks for sibling clones (prd, uat, main, tester) at the same level as
    the current clone root (3 directories above projects.json).
    """
    own = PROJECTS_FILE
    clone_root = own.parent.parent.parent  # apps/dashboard -> apps -> clone root
    project_root = clone_root.parent       # parent of clone root (nested layout)

    found = [own]
    for variant in ("prd", "uat", "main", "tester"):
        candidate = project_root / variant / "apps" / "dashboard" / "projects.json"
        if candidate.resolve() != own.resolve() and candidate.exists():
            found.append(candidate)
    return found


def get_project_environments(repo: str) -> dict[str, str]:
    """Return the environments dict for the given repo from projects.json.

    Returns {} if the project is not found or has no environments key.
    """
    projects = load_projects()
    proj = next((p for p in projects if p["repo"] == repo), None)
    if not proj:
        return {}
    return dict(proj.get("environments") or {})


def save_project_display_fields(
    repo: str,
    *,
    name: Optional[str] = None,
    icon: Optional[str] = None,
    color: Optional[str] = None,
    tracked: Optional[bool] = None,
) -> None:
    """Persist display identity fields to projects.json for *repo*."""
    if not PROJECTS_FILE.exists():
        return
    projects = json.loads(PROJECTS_FILE.read_text())
    updated = False
    for proj in projects:
        if proj.get("repo") != repo:
            continue
        if name is not None:
            proj["name"] = name
        if icon is not None:
            proj["icon"] = icon
        if color is not None:
            proj["color"] = color
        if tracked is not None:
            proj["tracked"] = tracked
        updated = True
        break
    if updated:
        PROJECTS_FILE.write_text(json.dumps(projects, indent=2))


def save_project_environments(repo: str, envs: dict[str, str]) -> None:
    """Persist the environments dict for the given repo to projects.json.

    Merges the supplied envs into the existing environments key rather than
    replacing the whole key, so other envs not in this call are preserved.
    """
    if not PROJECTS_FILE.exists():
        return
    projects = json.loads(PROJECTS_FILE.read_text())
    for proj in projects:
        if proj.get("repo") == repo:
            existing = dict(proj.get("environments") or {})
            existing.update(envs)
            proj["environments"] = existing
            break
    PROJECTS_FILE.write_text(json.dumps(projects, indent=2))


def remove_project(repo: str) -> list[str]:
    """Remove a project from all projects.json copies. Returns list of removed file paths."""
    removed = []
    for path in _find_all_projects_jsons():
        if not path.exists():
            continue
        projects = json.loads(path.read_text())
        new_projects = [p for p in projects if p.get("repo") != repo]
        if len(new_projects) < len(projects):
            path.write_text(json.dumps(new_projects, indent=2))
            removed.append(str(path))
    return removed


def add_project(repo: str, icon: str = "ti-folder", color: str = "gray") -> dict:
    """Validate and append a new project to projects.json. Returns the new project dict."""
    import subprocess as _sp
    projects = load_projects()

    # Normalise owner/repo format
    repo = repo.strip().rstrip("/")
    if repo.startswith("https://github.com/"):
        repo = repo[len("https://github.com/"):]
    elif repo.startswith("github.com/"):
        repo = repo[len("github.com/"):]
    if repo.endswith(".git"):
        repo = repo[:-4]

    parts = repo.split("/")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ValueError(f"Invalid repo format: {repo!r}. Expected owner/repo.")

    # Check for duplicates
    if any(p["repo"] == repo for p in projects):
        raise FileExistsError(f"Project already added: {repo}")

    # Verify repo exists via gh CLI
    r = _sp.run(
        ["gh", "repo", "view", repo],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise ValueError(f"GitHub repo not found: {repo}")

    # Derive display name
    name = parts[1].replace("-", " ").replace("_", " ").title()

    new_proj = {
        "repo": repo,
        "name": name,
        "icon": icon or "ti-folder",
        # A new project gets the first colour not in use (#3108); a real hex pick is kept.
        "color": (color if (color or "").startswith("#") and color.upper() not in
                  {project_colors.to_hex(p.get("color")) for p in projects}
                  else project_colors.next_free([p.get("color") for p in projects])),
        "color_v2": True,
        "active_sprints": {},
    }
    projects.append(new_proj)
    PROJECTS_FILE.write_text(json.dumps(projects, indent=2))
    return new_proj


def get_all_projects(agents: list[dict]) -> dict:
    projects = load_projects()
    result   = []
    total_open   = 0
    total_active = 0
    total_uat    = 0
    active_sprint_set: set[str] = set()

    for proj in projects:
        repo     = proj["repo"]
        as_map   = proj.get("active_sprints", {})
        sprint_num  = max((int(k) for k in as_map), default=None)
        sprint_info = as_map.get(str(sprint_num)) if sprint_num else None

        # Always fetch all open issues for accurate open-ticket count
        all_open: list[dict] = []
        try:
            all_open = github_client.list_open_issues(repo_name=repo, limit=200)
        except Exception:
            pass

        # For sprint-specific metrics (progress, ETA), fetch sprint-scoped issues
        sprint_issues: list[dict] = []
        if sprint_num:
            try:
                sprint_issues = github_client.list_issues(sprint_num, repo_name=repo)
            except Exception:
                pass

        open_i   = all_open  # all open issues for this repo
        active_i = [i for i in open_i if _ticket_status(i) in ("in-progress", "SIT", "UAT")]
        uat_i    = [i for i in open_i if any(l["name"] == "UAT" for l in i.get("labels", []))]

        if sprint_num and open_i:
            active_sprint_set.add(f"{repo}:sprint-{sprint_num}")

        total_open   += len(open_i)
        total_active += len(active_i)
        total_uat    += len(uat_i)

        # ETA and progress are sprint-scoped; only meaningful when a sprint is active
        eta      = _compute_eta(sprint_issues, sprint_info) if sprint_num else {"value": "TBD", "sub": "no active sprint", "status": "idle"}
        progress = _compute_progress(sprint_issues) if sprint_num else {"closed": 0, "total": 0, "pct": 0}
        proj_agents = _project_agents(proj, agents)

        # AC-9: read app_port from runtime/port file in the coder worktree
        worktree = _worktree_path_for_repo(repo)
        app_port = _read_runtime_port(worktree) if worktree else None

        result.append({
            "repo":             repo,
            "id":               _repo_id(repo),
            "name":             proj.get("name", repo.split("/")[-1]),
            "icon":             proj.get("icon", "ti-folder"),
            "color":            _color_hex(proj),
            "current_sprint":   sprint_num,
            "sprint_label":     f"sprint-{sprint_num}" if sprint_num else "",
            "sprint_theme":     (sprint_info or {}).get("theme", ""),
            "has_active_sprint": sprint_num is not None,
            "progress":         progress,
            "bar_status":       _bar_status(sprint_info, eta["status"]) if sprint_num else "idle",
            "eta":              eta,
            "agents":           [
                {"name": a["name"], "status": a["status"], "session_id": a["session_id"]}
                for a in proj_agents
            ],
            "uatCount":    len(uat_i),
            "activeCount": len(active_i),
            "openCount":   len(open_i),
            "app_port":    app_port,
        })

    working_agents = sum(1 for a in agents if a.get("status") == "working")

    # Global token totals for today
    global_tok = db.get_tokens_today()
    global_total = global_tok["input_tokens"] + global_tok["output_tokens"]

    return {
        "projects": result,
        "metrics": {
            "active_sprints":  len(active_sprint_set),
            "active_projects": sum(1 for p in result if p["has_active_sprint"]),
            "active_tickets":  total_active,
            "awaiting_uat":    total_uat,
            "open_tickets":    total_open,
            "tokens_today":    global_total,
            "cost_today_usd":  _cost_usd(global_tok["input_tokens"], global_tok["output_tokens"]),
            "working_agents":  working_agents,
        },
    }


def get_project_details(repo: str, agents: list[dict]) -> dict:
    projects   = load_projects()
    proj       = next((p for p in projects if p["repo"] == repo), None)
    if not proj:
        return {"tickets": [], "agents": [], "github_url": f"https://github.com/{repo}/issues"}

    as_map     = proj.get("active_sprints", {})
    sprint_num = max((int(k) for k in as_map), default=None)

    # Always fetch all open issues (no sprint filter) — sorted by status priority then updatedAt
    try:
        all_open = github_client.list_open_issues_with_body(repo_name=repo, limit=100)
    except Exception:
        all_open = []

    # Sort by status priority (SIT > UAT > in-progress > blocked > backlog),
    # then most-recently-updated first within each group.
    # Python's sort is stable: sort by updatedAt desc first, then by priority asc.
    _status_order = {"SIT": 0, "UAT": 1, "in-progress": 2, "blocked": 3, "backlog": 4}
    open_issues = sorted(all_open, key=lambda i: i.get("updatedAt") or "", reverse=True)
    open_issues = sorted(open_issues, key=lambda i: _status_order.get(_ticket_status(i), 99))

    feature_branches: dict[int, str] = {}
    try:
        feature_branches = github_client.list_feature_branches(repo_name=repo)
    except Exception:
        pass

    tickets = []
    for issue in open_issues:
        status = _ticket_status(issue)
        tickets.append({
            "number":         issue["number"],
            "title":          issue["title"],
            "status":         status,
            "url":            issue["url"],
            "assignee":       (issue.get("assignees") or [{}])[0].get("login"),
            "updated_at":     issue.get("updatedAt", ""),
            "is_uat":         status == "UAT",
            "feature_branch": feature_branches.get(issue["number"]),
            "sprint_label":   _ticket_sprint_label(issue),
            "labels":         [l["name"] for l in issue.get("labels", [])],
            "body":           issue.get("body") or "",
            "milestone":      github_client.milestone_view(issue),
        })

    proj_agents = _project_agents(proj, agents)
    agent_details = [
        {
            "session_id":  a["session_id"],
            "name":        a["name"],
            "status":      a["status"],
            "last_tool":   a.get("last_tool"),
            "last_seen":   a["last_seen"],
            "working_dir": a.get("working_dir", ""),
        }
        for a in proj_agents
    ]

    github_url = (
        f"https://github.com/{repo}/issues?q=is:open+label:sprint-{sprint_num}"
        if sprint_num else f"https://github.com/{repo}/issues"
    )

    # Per-project token data (keyed by repo basename to match what the hook stores)
    proj_name = repo.split("/")[-1]
    proj_tok  = db.get_tokens_today(project=proj_name)
    proj_total = proj_tok["input_tokens"] + proj_tok["output_tokens"]

    return {
        "tickets":       tickets,
        "agents":        agent_details,
        "github_url":    github_url,
        "tokens_today":  proj_total,
        "cost_today_usd": _cost_usd(proj_tok["input_tokens"], proj_tok["output_tokens"]),
    }
