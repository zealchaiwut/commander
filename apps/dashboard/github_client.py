"""
GitHub integration via the `gh` CLI.
Repo auto-detected from `git remote get-url origin`; set GITHUB_REPO in .env to override.
All read functions accept an optional repo_name to support multi-repo setups.
Results cached for CACHE_TTL seconds.
"""
import json
import logging
import os
import re
import subprocess
from datetime import datetime, timezone
import time
from pathlib import Path
from typing import Optional

from config import TEST_GITHUB_REPO

_logger = logging.getLogger(__name__)

try:
    import api_volume as _api_volume
except ImportError:
    _api_volume = None  # type: ignore[assignment]
_GH_DEBUG = os.environ.get("COMMANDER_GH_API_DEBUG", "").strip() == "1"
# gh subcommands that route through GraphQL (shared 5000/hr budget).
_GH_GRAPHQL_SUBCMDS = frozenset({
    ("issue", "list"), ("issue", "view"), ("issue", "create"),
    ("label", "list"), ("pr", "list"), ("pr", "view"),
})

CACHE_TTL = 30.0
SPRINT_RE = re.compile(r"^sprint-(\d+)$")
SPRINT_LABEL_RE_ALL = re.compile(r"^sprint-(\d+)(?:\.(\d+))?$")
# READ-only: recognises both spellings for backward compat with old tickets
STATUS_LABELS = {"in-progress", "SIT", "UAT", "UAT-approved", "needs-rework", "need-rework", "blocked"}

_cache: dict[str, tuple[float, object]] = {}
_detected_repo: str | None = None


class SprintRunLockError(RuntimeError):
    """Raised when a non-status label mutation is attempted during a sprint run."""


def _refuse_if_sprint_running(action: str) -> None:
    """Refuse non-status label mutations while a sprint run holds the lock.

    During an active sprint run (COMMANDER_SPRINT_RUNNING set to any non-empty
    value — the orchestrator sets it to the sprint label, not the literal "1";
    an exact "1" comparison made this guard inert, issue #1689) only status
    labels may change; sprint-N assignment and sprint-label strips must be
    frozen (issue #754). Mirrors the existing "refuse if running" guards
    elsewhere. When the lock is not held this is a no-op, so existing behavior
    is unchanged.
    """
    lock_value = os.environ.get("COMMANDER_SPRINT_RUNNING", "")
    if lock_value.strip():
        raise SprintRunLockError(
            f"Sprint run active (COMMANDER_SPRINT_RUNNING={lock_value!r}): "
            f"refusing to {action}. Sprint and other non-status labels are "
            f"frozen until the run ends."
        )


# ── repo resolution ───────────────────────────────────────────────────────────

import contextvars as _cv  # noqa: E402

# Set by the pure-local polled endpoints (#2850): repo() must not shell out to git.
local_only: _cv.ContextVar[bool] = _cv.ContextVar("github_local_only", default=False)


async def require_local_only() -> None:
    """FastAPI dependency: forbid the git remote lookup for this request (#2850)."""
    local_only.set(True)


def repo() -> str:
    env_repo = os.environ.get("GITHUB_REPO", "").strip()
    if env_repo:
        return env_repo
    global _detected_repo
    if _detected_repo:
        return _detected_repo
    if local_only.get():
        raise ValueError("repo detection via git is disabled for pure-local endpoints")
    try:
        r = _timed_run(
            subprocess.run,
            ["git", "remote", "get-url", "origin"],
            capture_output=True, text=True, check=True,
            cwd=Path(__file__).parent,
        )
        url = r.stdout.strip()
        m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?\s*$", url)
        if m:
            _detected_repo = m.group(1)
            return _detected_repo
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    raise ValueError(
        "Cannot determine GitHub repo. "
        "Set GITHUB_REPO=owner/repo in .env, "
        "or ensure the 'origin' remote points to GitHub."
    )


def get_repo_for_operation(repo_name: str | None = None) -> str:
    """Resolve target repo, redirecting to the sandbox repo only in EXPLICIT test mode.

    HOTFIX: previously redirected ALL commander-self operations including dashboard
    READ operations, which broke the dashboard (sandbox was empty → 0 tickets shown).

    Redirect ONLY when COMMANDER_TEST_MODE=1 is explicitly set (e.g. by agents).
    Dashboard reads against commander itself now correctly hit the real repo.

    Override the sandbox target with COMMANDER_TEST_REPO env var.
    """
    resolved = repo_name or repo()
    test_mode = os.environ.get("COMMANDER_TEST_MODE", "").strip() == "1"
    if test_mode:
        return os.environ.get("COMMANDER_TEST_REPO", TEST_GITHUB_REPO)
    return resolved


def _r(repo_name: str | None) -> str:
    return get_repo_for_operation(repo_name)


# ── DB mirror read path (issue #756) ──────────────────────────────────────────
# The dashboard read model is the local DB. Issue reads are served from the
# `issues` mirror table (kept fresh by github_events_sync.sync_issues_mirror)
# so renders/polls consume zero GitHub rate-limit quota. When the mirror is
# empty or unavailable (e.g. before the first sync) callers fall back to gh.


def _mirror_issues(repo_name: str) -> list[dict] | None:
    """Return mirrored issues for *repo_name*, or None to signal gh fallback.

    Returns None when DB access is unavailable or the mirror has no rows yet, so
    the caller can fall back to a live `gh` fetch during bootstrap.
    """
    if not os.environ.get("DB_PATH"):
        return None
    try:
        import db  # lazy: db.py exits if DB_PATH is unset at import time
        rows = db.get_mirrored_issues(repo_name)
    except Exception:
        return None
    return rows or None


def _mirror_issue(repo_name: str, issue_number: int) -> dict | None:
    """Return a single mirrored issue, or None to signal gh fallback."""
    if not os.environ.get("DB_PATH"):
        return None
    try:
        import db
        return db.get_mirrored_issue(repo_name, issue_number)
    except Exception:
        return None


def _mirror_milestones(repo: str, state: str | None = None) -> list[dict] | None:
    """Return mirrored milestones for repo, or None/[] to signal gh fallback.

    Returns None when DB is unavailable; returns [] when DB is available but
    the mirror is not yet populated. Both trigger the live gh fallback.
    `state` of None or "all" fetches all states.
    """
    if not os.environ.get("DB_PATH"):
        return None
    try:
        import db
        db_state = None if (state is None or state == "all") else state
        return db.get_mirrored_milestones(repo, state=db_state)
    except Exception:
        return None


def _mirror_labels(repo_name: str) -> list[dict] | None:
    """Return {name, color} for every label on any mirrored issue, or None.

    Derived from the issues mirror, so it costs zero GitHub quota — unlike
    `gh label list`, which goes through GraphQL. Labels that exist in the repo
    but are attached to no issue won't appear; callers that need the complete
    label registry (e.g. the ticket-creation label picker) keep using gh.
    """
    mirror = _mirror_issues(repo_name)
    if mirror is None:
        return None
    seen: dict[str, str] = {}
    for iss in mirror:
        for lbl in iss.get("labels") or []:
            name = lbl.get("name") if isinstance(lbl, dict) else lbl
            if name and name not in seen:
                seen[name] = (lbl.get("color") or "") if isinstance(lbl, dict) else ""
    return [{"name": n, "color": c} for n, c in seen.items()]


# ── cache ─────────────────────────────────────────────────────────────────────

# Label registries change rarely (label create/delete, not issue activity), so
# their gh fallback gets a longer TTL than issue data. Write paths invalidate
# these keys explicitly (create_label), so fresh creates still appear at once.
_TTL_BY_PREFIX = {
    "labels:": 300.0,
    "sprint_labels:": 300.0,
    "sprint_labels_live:": 300.0,
    "sprints:": 300.0,
    # Summary issues change only when a sprint finishes; 120s staleness is fine
    # and cuts the board/nav polling burn on this (GraphQL) query ~4x further.
    "summary_issues:": 120.0,
}


def _ttl_for(key: str) -> float:
    for prefix, ttl in _TTL_BY_PREFIX.items():
        if key.startswith(prefix):
            return ttl
    return CACHE_TTL


def _cached(key: str, fn):
    now = time.monotonic()
    if key in _cache and now - _cache[key][0] < _ttl_for(key):
        if _api_volume:
            _api_volume.record_gc_hit()
        return _cache[key][1]
    if _api_volume:
        _api_volume.record_gc_miss()
    val = fn()
    _cache[key] = (now, val)
    return val


def invalidate(prefix: str = ""):
    for k in [k for k in _cache if k.startswith(prefix)]:
        del _cache[k]


def _gh_transport_label(gh_args: tuple[str, ...]) -> str:
    """Classify a gh invocation for COMMANDER_GH_API_DEBUG logging."""
    if not gh_args:
        return "other"
    if gh_args[0] == "api":
        return "rest"
    if len(gh_args) >= 2 and (gh_args[0], gh_args[1]) in _GH_GRAPHQL_SUBCMDS:
        return "graphql"
    if gh_args[0] in {"issue", "label", "pr"}:
        return "graphql"
    return "other"


def _log_gh_call(gh_args: tuple[str, ...]) -> None:
    if not _GH_DEBUG:
        return
    preview = " ".join(str(a) for a in gh_args[:4])
    if len(gh_args) > 4:
        preview += " …"
    _logger.info(
        "gh_call transport=%s cmd=%s",
        _gh_transport_label(gh_args),
        preview,
    )


try:
    from request_timing import timed_run as _timed_run
except ImportError:  # pragma: no cover - used outside the dashboard path
    def _timed_run(runner, *a, **k):
        return runner(*a, **k)


def _json(*args) -> object:
    _log_gh_call(args)
    if _api_volume:
        _api_volume.record_gh_subprocess()
    r = _timed_run(subprocess.run, ["gh", *args], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


_DRY_RUN_VERBS = frozenset({"create", "edit", "comment", "close", "reopen", "delete"})


def _dry_run_issue_write(args) -> str | None:
    """COMMANDER_TICKET_SINK=dry-run: record a mutating `gh issue` call, never run it (#2961)."""
    import ticket_sink  # noqa: PLC0415
    if not ticket_sink.is_dry_run():
        return None
    if len(args) < 2 or args[0] != "issue" or args[1] not in _DRY_RUN_VERBS:
        return None
    a = list(args)

    def _opt(flag):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else None

    fields = {"verb": args[1], "repo": _opt("--repo"), "title": _opt("--title")}
    if args[1] == "create":
        return ticket_sink.record("create", **fields)["url"]
    if len(a) > 2 and a[2].isdigit():
        ticket_sink.record(args[1], number=int(a[2]), **fields)
    return ""


def _run(*args) -> str:
    _dry = _dry_run_issue_write(args)
    if _dry is not None:
        return _dry
    _log_gh_call(args)
    if _api_volume:
        _api_volume.record_gh_subprocess()
    r = _timed_run(subprocess.run, ["gh", *args], capture_output=True, text=True, check=True)
    return r.stdout.strip()


# ── classification ────────────────────────────────────────────────────────────

def is_sprint_summary(issue: dict) -> bool:
    """True for a "Sprint N Executive Summary" issue: a report, never a ticket to count."""
    return any((lbl.get("name") if isinstance(lbl, dict) else lbl) == "sprint-summary"
               for lbl in issue.get("labels") or [])


def is_backlog_ticket(issue: dict) -> bool:
    """Work still to do: in the backlog column and not a sprint summary."""
    return classify_issue(issue) == "backlog" and not is_sprint_summary(issue)


def classify_issue(issue: dict) -> str:
    labels = {lbl["name"] for lbl in issue.get("labels", [])}
    if issue.get("state") == "closed" or "UAT-approved" in labels:
        return "done"
    if "UAT" in labels:
        return "uat"
    if "SIT" in labels:
        return "sit"
    if "in-progress" in labels:
        return "in-progress"
    return "backlog"


# ── read operations ───────────────────────────────────────────────────────────

def list_issues(sprint: int, repo_name: str | None = None) -> list[dict]:
    r = _r(repo_name)
    sprint_label = f"sprint-{sprint}"
    mirror = _mirror_issues(r)
    if mirror is not None:
        issues = [
            i for i in mirror
            if any(lbl.get("name") == sprint_label for lbl in i.get("labels", []))
        ]
        return [{"column": classify_issue(i), **i} for i in issues]
    if _api_volume:
        _api_volume.record_mirror_fallback()
    key = f"issues:{r}:{sprint}"
    def fetch():
        issues = _json(
            "issue", "list", "--repo", r,
            "--label", sprint_label,
            "--state", "all",
            "--json", "number,title,labels,assignees,state,url,createdAt,updatedAt",
            "--limit", "200",
        )
        return [{"column": classify_issue(i), **i} for i in issues]
    return _cached(key, fetch)


def list_open_issues(repo_name: str | None = None, limit: int = 20) -> list[dict]:
    """List open issues for a repo, regardless of sprint label."""
    r = _r(repo_name)
    mirror = _mirror_issues(r)
    if mirror is not None:
        return [i for i in mirror if i.get("state") == "open"][:limit]
    key = f"open_issues:{r}"
    def fetch():
        return _json(
            "issue", "list", "--repo", r,
            "--state", "open",
            "--json", "number,title,labels,assignees,state,url,createdAt,updatedAt",
            "--limit", str(limit),
        )
    return _cached(key, fetch)


def list_all_open_issues(repo_name: str | None = None, limit: int = 200) -> list[dict]:
    """List all open issues with column classification (no sprint filter)."""
    r = _r(repo_name)
    mirror = _mirror_issues(r)
    if mirror is not None:
        issues = [i for i in mirror if i.get("state") == "open"][:limit]
        return [{"column": classify_issue(i), **i} for i in issues]
    key = f"all_open_issues:{r}"
    def fetch():
        issues = _json(
            "issue", "list", "--repo", r,
            "--state", "open",
            "--json", "number,title,labels,assignees,state,url,createdAt,updatedAt",
            "--limit", str(limit),
        )
        return [{"column": classify_issue(i), **i} for i in issues]
    return _cached(key, fetch)


def list_open_issues_with_body(repo_name: str | None = None, limit: int = 200) -> list[dict]:
    """List open issues including body field — needed for size estimation."""
    r = _r(repo_name)
    mirror = _mirror_issues(r)
    if mirror is not None:
        issues = [i for i in mirror if i.get("state") == "open"][:limit]
        return [i if "body" in i else {**i, "body": _fetch_body(i["number"], r)} for i in issues]
    key = f"open_issues_body:{r}"
    def fetch():
        return _json(
            "issue", "list", "--repo", r,
            "--state", "open",
            "--json", "number,title,labels,assignees,state,url,body,milestone,createdAt,updatedAt",
            "--limit", str(limit),
        )
    return _cached(key, fetch)


def _fetch_body(number: int, repo: str) -> str:
    """Body for one mirrored issue that lacks it; "" when GitHub can't answer."""
    try:
        return get_issue_live(number, repo_name=repo).get("body") or ""
    except Exception:
        return ""


def cached_open_issues_with_body(repo_name: str | None = None) -> list[dict] | None:
    """Cache-only read of open issues with body — never triggers a GitHub call.

    Returns the DB mirror (local, no GitHub quota) whenever it has rows, even if
    some rows lack a body; else the
    in-memory cache populated by ``list_open_issues_with_body`` (even if past
    its TTL — serving slightly stale data is fine for a read-only preview and
    is preferable to spending a GitHub API call). Returns ``None`` when no
    cached data exists yet, so the caller can degrade gracefully.

    Used by read-only preview surfaces that must add zero GitHub API calls
    (issue #809).
    """
    r = _r(repo_name)
    mirror = _mirror_issues(r)
    if mirror is not None:
        return [i for i in mirror if i.get("state") == "open"]
    entry = _cache.get(f"open_issues_body:{r}")
    if entry is None:
        return None
    return entry[1]  # type: ignore[return-value]


def get_issue(issue_number: int, repo_name: str | None = None) -> dict:
    """Fetch a single issue by number including body."""
    r = _r(repo_name)
    mirror = _mirror_issue(r, issue_number)
    if mirror is not None and "body" in mirror:
        return mirror
    return _json(
        "issue", "view", str(issue_number), "--repo", r,
        "--json", "number,title,labels,assignees,state,stateReason,url,body,createdAt,updatedAt",
    )


def get_issue_live(issue_number: int, repo_name: str | None = None) -> dict:
    """Fetch a single issue from live GitHub, bypassing the SQLite mirror.

    Use this only in write-verify paths where the mirror may not have refreshed
    yet (e.g. sprint-creation label verification — issue #1822).  Normal read
    paths should use get_issue() to stay within the zero-quota model.
    """
    r = _r(repo_name)
    return _json(
        "issue", "view", str(issue_number), "--repo", r,
        "--json", "number,title,labels,assignees,state,stateReason,url,body,createdAt,updatedAt",
    )


def ensure_sprint_label(sprint_num: int, repo_name: str | None = None) -> None:
    """Create sprint-N label if it doesn't exist (colour #0075ca)."""
    r = _r(repo_name)
    label_name = f"sprint-{sprint_num}"
    try:
        _run("label", "create", label_name, "--repo", r,
             "--color", "0075ca", "--description", f"Sprint {sprint_num} issues")
    except subprocess.CalledProcessError:
        # Label already exists — that's fine
        pass
    invalidate(f"sprints:{r}")
    invalidate(f"sprint_labels:{r}")
    invalidate(f"sprint_labels_live:{r}")


def create_sprint_label_strict(sprint_num: int, repo_name: str | None = None) -> None:
    """Create sprint-N label, raising on any failure (no swallow).

    Unlike ``ensure_sprint_label``, this does not treat errors as "already
    exists" — the verified New Sprint flow (issue #857) needs real failures
    (rate limit, network) to propagate so it can retry and roll back.
    """
    r = _r(repo_name)
    label_name = f"sprint-{sprint_num}"
    _run("label", "create", label_name, "--repo", r,
         "--color", "0075ca", "--description", f"Sprint {sprint_num} issues")
    invalidate(f"sprints:{r}")
    invalidate(f"sprint_labels:{r}")
    invalidate(f"sprint_labels_live:{r}")
    invalidate(f"labels:{r}")


def sprint_label_exists(sprint_num: int, repo_name: str | None = None) -> bool:
    """Return True if sprint-N exists on the repo (fresh, uncached check).

    Used to verify label creation actually landed (issue #857) rather than
    trusting a clean gh exit code.
    """
    r = _r(repo_name)
    label_name = f"sprint-{sprint_num}"
    labels = _json("label", "list", "--repo", r, "--json", "name", "--limit", "300")
    return any(lbl.get("name") == label_name for lbl in labels)


def delete_label(label_name: str, repo_name: str | None = None) -> None:
    """Delete a GitHub label by name."""
    r = _r(repo_name)
    _run("label", "delete", label_name, "--repo", r, "--yes")
    invalidate(f"sprints:{r}")
    invalidate(f"sprint_labels:{r}")
    invalidate(f"sprint_labels_live:{r}")
    invalidate(f"open_issues:{r}")
    invalidate(f"open_issues_body:{r}")
    invalidate(f"issues:{r}:")


def edit_label(old_name: str, new_name: str, description: str | None = None,
               repo_name: str | None = None) -> None:
    """Rename a GitHub label in-place. GitHub updates all issues automatically."""
    r = _r(repo_name)
    cmd = ["label", "edit", old_name, "--repo", r, "--name", new_name]
    if description is not None:
        cmd += ["--description", description]
    _run(*cmd)
    invalidate(f"sprints:{r}")
    invalidate(f"open_issues:{r}")
    invalidate(f"open_issues_body:{r}")
    invalidate(f"issues:{r}:")
    invalidate(f"labels:{r}")


def assign_sprint(issue_id: int, sprint_num: int | None, repo_name: str | None = None) -> None:
    """Assign (or remove) a sprint-N label on an issue.

    If sprint_num is None, removes all sprint-* labels and adds 'backlog'.
    If sprint_num is set, ensures the label exists, removes other sprint-* labels
    and removes the 'backlog' label if present, then adds sprint-N.
    """
    _refuse_if_sprint_running("change sprint assignment")
    r = _r(repo_name)

    # Find existing sprint labels on the issue
    issue = get_issue(issue_id, repo_name=repo_name)
    current_labels = [lbl["name"] for lbl in issue.get("labels", [])]
    current_sprint_labels = [lbl for lbl in current_labels if SPRINT_LABEL_RE_ALL.match(lbl)]

    if sprint_num is None:
        # Remove all sprint labels (ticket moves to backlog)
        to_add_backlog = "backlog" not in current_labels
        if current_sprint_labels or to_add_backlog:
            cmd = ["issue", "edit", str(issue_id), "--repo", r]
            for lbl in current_sprint_labels:
                cmd += ["--remove-label", lbl]
            if to_add_backlog:
                cmd += ["--add-label", "backlog"]
            _run(*cmd)
    else:
        ensure_sprint_label(sprint_num, repo_name=repo_name)
        target_label = f"sprint-{sprint_num}"
        add_labels = [target_label]
        # Remove other sprint labels and also remove 'backlog' label if present
        remove_labels = [lbl for lbl in current_sprint_labels if lbl != target_label]
        if "backlog" in current_labels:
            remove_labels.append("backlog")
        update_labels(issue_id, add=add_labels, remove=remove_labels, repo_name=repo_name)

    invalidate(f"issues:{r}:")
    invalidate(f"open_issues:{r}")
    invalidate(f"open_issues_body:{r}")
    invalidate(f"sprints:{r}")
    invalidate(f"latest_sprint:{r}")


def list_feature_branches(repo_name: str | None = None) -> dict[int, str]:
    """Return a mapping of issue_number -> branch_name for feature branches."""
    r = _r(repo_name)
    key = f"feature_branches:{r}"
    def fetch():
        result = subprocess.run(
            ["git", "branch", "-r"],
            capture_output=True, text=True,
        )
        mapping: dict[int, str] = {}
        import re as _re
        for line in result.stdout.splitlines():
            line = line.strip().replace("origin/", "")
            m = _re.match(r"feature/(\d+)-", line)
            if m:
                mapping[int(m.group(1))] = line
        return mapping
    return _cached(key, fetch)


def list_recent_closed(repo_name: str | None = None, limit: int = 5) -> list[dict]:
    r = _r(repo_name)
    mirror = _mirror_issues(r)
    if mirror is not None:
        closed = [i for i in mirror if i.get("state") == "closed"]
        if closed:
            closed.sort(key=lambda i: i.get("updatedAt") or "", reverse=True)
            return closed[:limit]
    key = f"recent_closed:{r}"
    def fetch():
        return _json(
            "issue", "list", "--repo", r,
            "--state", "closed",
            "--json", "number,title,labels,assignees,state,url,updatedAt",
            "--limit", str(limit),
        )
    return _cached(key, fetch)


def group_issues_by_sprint(repo_name: str | None = None) -> dict[int, list[dict]] | None:
    """Group all issues (open + closed) by their plain sprint-N label number.

    Uses the DB mirror when available — a single O(n) pass vs N separate
    list_issues() calls each doing their own O(n) scan. Returns None when the
    mirror is not populated so callers can fall back to per-sprint gh calls.
    """
    r = _r(repo_name)
    mirror = _mirror_issues(r)
    if mirror is None:
        return None
    result: dict[int, list[dict]] = {}
    for issue in mirror:
        col = classify_issue(issue)
        issue_with_col: dict = {"column": col, **issue}
        for lbl in issue.get("labels", []):
            name = lbl.get("name", "") if isinstance(lbl, dict) else ""
            m = SPRINT_RE.match(name)
            if m:
                n = int(m.group(1))
                result.setdefault(n, []).append(issue_with_col)
                break  # one sprint label per issue is sufficient for grouping
    return result


def _live_sprint_label_names(repo_name: str) -> list[str]:
    """Sprint-* label names from a TTL-cached ``gh label list`` (300s).

    The issues mirror only sees labels attached to an issue, so an EMPTY sprint
    label (0 issues — e.g. an orphan left by a rolled-back create, or a sprint
    whose tickets all hot-swapped away) is invisible to it. That hid the label
    from the board and broke New Sprint with "label already exists". Unioning a
    periodically-refreshed live label list (issue #1C-B) surfaces every existing
    sprint label; the 300s TTL keeps the GraphQL cost to ~12 calls/hr/repo.
    """
    r = _r(repo_name)
    key = f"sprint_labels_live:{r}"
    def fetch():
        try:
            labels = _json("label", "list", "--repo", r, "--json", "name", "--limit", "300")
        except Exception:
            return []
        return [lbl["name"] for lbl in labels
                if isinstance(lbl, dict) and SPRINT_LABEL_RE_ALL.match(lbl.get("name", ""))]
    return _cached(key, fetch)


def _all_sprint_label_names(repo_name: str) -> set[str]:
    """Return the set of sprint label names for *repo_name*.

    Live registry is authoritative when available: only labels present in the
    live list are returned (zombie-sprint guard, issue #1355).  When live is
    empty (GitHub down or no sprint labels yet) the mirror is used unfiltered
    as fallback so the board stays usable offline."""
    live = set(_live_sprint_label_names(repo_name))
    mirror = _mirror_labels(repo_name)
    if mirror is None:
        return live
    if live:
        # Live succeeded — it is the authoritative source; mirror adds nothing
        # here because A ∪ (B ∩ A) == A for any sets A, B.
        return live
    # Live is empty (gh down or no sprint labels yet) — fall back to mirror.
    mirror_sprint = {lbl["name"] for lbl in mirror if SPRINT_LABEL_RE_ALL.match(lbl["name"])}
    return mirror_sprint


def list_sprints(repo_name: str | None = None) -> list[int]:
    r = _r(repo_name)
    names = _all_sprint_label_names(r)
    return sorted({int(m.group(1)) for n in names if (m := SPRINT_RE.match(n))})


def list_merged_sprint_branches(repo_name: str | None = None) -> set[str]:
    """Head ref names of merged PRs (e.g. ``sprint/sprint-9``).

    A sprint whose branch appears here AND whose tickets are all closed is
    shipped, so the board can drop it even without an Executive Summary issue or
    a local sign-off. One cached gh call per board load (not per sprint).
    Returns an empty set on any error.
    """
    r = _r(repo_name)
    key = f"merged_branches:{r}"

    def fetch():
        try:
            out = _json("pr", "list", "--repo", r, "--state", "merged",
                        "--json", "headRefName", "--limit", "200")
        except Exception:
            return set()
        return {p.get("headRefName") for p in (out or []) if p.get("headRefName")}

    return _cached(key, fetch)


def peek_merged_sprint_branches(repo_name: str | None = None) -> set[str]:
    """Cache-only view of :func:`list_merged_sprint_branches`; never calls gh (#2853)."""
    hit = _cache.get(f"merged_branches:{_r(repo_name)}")
    return set(hit[1]) if hit and hit[1] else set()


def list_open_issues_for_planning(repo_name: str | None = None,
                                  limit: int = 300) -> list[dict]:
    """Open issues with the fields the sprint planner needs (issue #861).

    Like ``list_open_issues_with_body`` but also requests the ``milestone``
    field, so the planner can filter to the active milestone's open backlog
    (AC3). Uses the DB mirror when it already carries body+milestone, else a
    cached ``gh issue list``.
    """
    r = _r(repo_name)
    mirror = _mirror_issues(r)
    if mirror is not None and all(
            "body" in i and "milestone" in i for i in mirror):
        return [i for i in mirror if i.get("state") == "open"][:limit]
    key = f"open_issues_planning:{r}"

    def fetch():
        return _json(
            "issue", "list", "--repo", r,
            "--state", "open",
            "--json", "number,title,labels,assignees,state,url,body,milestone,createdAt,updatedAt",
            "--limit", str(limit),
        )

    return _cached(key, fetch)


def _sprint_label_sort_key_gc(label: str) -> tuple[int, int]:
    """Return (base, suffix) sort key for sprint labels (plain or dotted)."""
    m = SPRINT_LABEL_RE_ALL.match(label)
    if not m:
        return (0, 0)
    return (int(m.group(1)), int(m.group(2)) if m.group(2) else 0)


def list_sprint_labels(repo_name: str | None = None) -> list[str]:
    """Return all sprint labels (sprint-N and sprint-N.X) sorted naturally.

    Unions the issues-mirror labels with a TTL-cached live label list so empty
    sprint labels (attached to no issue) still appear (issue #1C-B)."""
    r = _r(repo_name)
    names = _all_sprint_label_names(r)
    return sorted(names, key=_sprint_label_sort_key_gc)


def get_label_color(label_name: str, repo_name: str | None = None) -> str | None:
    """Return the hex color (without #) of a GitHub label, or None if not found."""
    r = _r(repo_name)
    mirrored = _mirror_labels(r)
    if mirrored is not None:
        for lbl in mirrored:
            if lbl["name"] == label_name and lbl.get("color"):
                return lbl["color"]
    try:
        labels = _json("label", "list", "--repo", r, "--json", "name,color", "--limit", "200")
        for lbl in labels:
            if lbl["name"] == label_name:
                return lbl["color"]
    except Exception:
        pass
    return None


def create_label(name: str, color: str, description: str = "", repo_name: str | None = None) -> None:
    """Create a GitHub label with the given color. Ignores if it already exists."""
    r = _r(repo_name)
    try:
        _run("label", "create", name, "--repo", r,
             "--color", color, "--description", description)
    except subprocess.CalledProcessError:
        pass
    invalidate(f"sprints:{r}")
    invalidate(f"sprint_labels:{r}")
    invalidate(f"sprint_labels_live:{r}")
    invalidate(f"labels:{r}")


def assign_sprint_by_label(issue_id: int, sprint_label: str | None,
                           repo_name: str | None = None) -> None:
    """Assign (or remove) a sprint label on an issue by label string.

    Handles both plain sprint-N and dotted sprint-N.X labels.
    If sprint_label is None, removes all sprint-* labels.
    """
    _refuse_if_sprint_running("change sprint assignment")
    r = _r(repo_name)
    issue = get_issue(issue_id, repo_name=repo_name)
    current_labels = [lbl["name"] for lbl in issue.get("labels", [])]
    current_sprint_labels = [lbl for lbl in current_labels if SPRINT_LABEL_RE_ALL.match(lbl)]

    if sprint_label is None:
        to_add_backlog = "backlog" not in current_labels
        if current_sprint_labels or to_add_backlog:
            cmd = ["issue", "edit", str(issue_id), "--repo", r]
            for lbl in current_sprint_labels:
                cmd += ["--remove-label", lbl]
            if to_add_backlog:
                cmd += ["--add-label", "backlog"]
            _run(*cmd)
        invalidate(f"issues:{r}:")
        return

    to_add = [sprint_label] if sprint_label not in current_labels else []
    to_remove = [lbl for lbl in current_sprint_labels if lbl != sprint_label]
    to_remove += [lbl for lbl in ["backlog"] if lbl in current_labels]

    if to_add or to_remove:
        cmd = ["issue", "edit", str(issue_id), "--repo", r]
        for lbl in to_add:
            cmd += ["--add-label", lbl]
        for lbl in to_remove:
            cmd += ["--remove-label", lbl]
        _run(*cmd)
    invalidate(f"issues:{r}:")
    invalidate(f"open_issues_body:{r}")
    invalidate(f"open_issues:{r}")
    invalidate(f"sprints:{r}")
    invalidate(f"sprint_labels:{r}")
    invalidate(f"sprint_labels_live:{r}")
    invalidate(f"latest_sprint:{r}")


def latest_active_sprint(repo_name: str | None = None) -> Optional[int]:
    r = _r(repo_name)
    key = f"latest_sprint:{r}"
    def fetch():
        # Mirror-first path: group_issues_by_sprint is a single O(n) pass with
        # zero gh subprocess calls when the DB mirror is populated (issue #1783).
        grouped = group_issues_by_sprint(r)
        if grouped is not None:
            active: set[int] = set()
            for sprint_num, issues in grouped.items():
                for issue in issues:
                    if issue.get("state") == "open":
                        active.add(sprint_num)
                        break
            if active:
                return max(active)
            sprints = list_sprints(r)
            return sprints[-1] if sprints else None

        # Mirror unavailable — fall back to gh issue list (GraphQL).
        open_issues = _json(
            "issue", "list", "--repo", r,
            "--state", "open", "--json", "labels", "--limit", "500",
        )
        active = set()
        for issue in open_issues:
            for lbl in issue.get("labels", []):
                m = SPRINT_RE.match(lbl["name"])
                if m:
                    active.add(int(m.group(1)))
        if active:
            return max(active)
        sprints = list_sprints(r)
        return sprints[-1] if sprints else None
    return _cached(key, fetch)


def _pr_from_rest(pr: dict) -> dict:
    """Map a REST pull-request object to the gh-CLI shape callers expect."""
    return {
        "number": pr.get("number"),
        "title": pr.get("title", ""),
        "state": (pr.get("state") or "").upper(),
        "url": pr.get("html_url", ""),
        "body": pr.get("body") or "",
        "headRefName": (pr.get("head") or {}).get("ref", ""),
        "baseRefName": (pr.get("base") or {}).get("ref", ""),
    }


def get_pr(pr_number: int, repo_name: str | None = None) -> dict:
    # REST (gh api) instead of `gh pr view` — pr view goes through GraphQL,
    # whose 5000/hr budget is the scarce one; REST has its own.
    # Cached at 30s TTL (key pr:{repo}:{number}) — invalidated on PR mutations.
    r = _r(repo_name)
    key = f"pr:{r}:{pr_number}"
    def fetch():
        return _pr_from_rest(_json("api", f"repos/{r}/pulls/{pr_number}"))
    return _cached(key, fetch)


def find_open_pr_for_head(head_branch: str, repo_name: str | None = None) -> dict | None:
    """Return the first open PR whose head branch matches head_branch, or None.

    Cached at 30s TTL (key pr_head:{repo}:{branch}) — invalidated on PR mutations.
    """
    r = _r(repo_name)
    key = f"pr_head:{r}:{head_branch}"
    owner = r.split("/")[0]
    def fetch():
        try:
            # REST instead of `gh pr list` (GraphQL). head filter needs owner:branch.
            prs = _json("api", f"repos/{r}/pulls?state=open&head={owner}:{head_branch}")
            return _pr_from_rest(prs[0]) if prs else None
        except subprocess.CalledProcessError:
            return None
    return _cached(key, fetch)


def sprint_branch_status(sprint_label: str, repo_name: str | None = None) -> dict:
    """GitHub state of ``sprint/<label>``: ``{open_pr, merged, ahead_by}`` (#2926).

    ``open_pr`` is True only for an open, unmerged PR with that head branch;
    ``ahead_by`` counts commits on the branch not reachable from develop.
    Raises on any gh failure so callers can distinguish "no PR" from "lookup
    failed". Cached at the usual 30s TTL.
    """
    r = _r(repo_name)
    branch = f"sprint/{sprint_label}"
    owner = r.split("/")[0]

    def fetch():
        prs = _json("api", f"repos/{r}/pulls?state=all&head={owner}:{branch}&per_page=100") or []
        merged = any(p.get("merged_at") for p in prs)
        open_pr = any(p.get("state") == "open" and not p.get("merged_at") for p in prs)
        ahead = 0
        if prs:
            try:
                cmp_ = _json("api", f"repos/{r}/compare/develop...{branch}")
                ahead = int((cmp_ or {}).get("ahead_by") or 0)
            except subprocess.CalledProcessError:
                ahead = 0  # branch deleted after merge: nothing ahead
        return {"open_pr": open_pr, "merged": merged, "ahead_by": ahead}
    return _cached(f"sprint_branch_status:{r}:{branch}", fetch)


def sprint_ready_to_merge(sprint_label: str, repo_name: str | None = None) -> bool:
    """True only when the sprint-branch PR is open+unmerged AND has commits ahead
    of develop. Any lookup error is logged and yields False (#2926)."""
    try:
        st = sprint_branch_status(sprint_label, repo_name)
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).error(
            "ready-to-merge PR lookup failed for %s: %s", sprint_label, exc)
        return False
    return bool(st["open_pr"] and not st["merged"] and st["ahead_by"] > 0)


def find_open_pr_for_base(base_branch: str, repo_name: str | None = None) -> dict | None:
    """Return the first open PR whose base (target) branch matches base_branch, or None.

    Used for the Deploy tab's "deploy-relevant PR" — e.g. the open sprint->develop
    PR for a uat environment, or a develop->main promotion PR for a prd/local one.
    Cached at 30s TTL (key pr_base:{repo}:{branch}) — invalidated on PR mutations.
    """
    r = _r(repo_name)
    key = f"pr_base:{r}:{base_branch}"
    def fetch():
        try:
            prs = _json("api", f"repos/{r}/pulls?state=open&base={base_branch}")
            return _pr_from_rest(prs[0]) if prs else None
        except subprocess.CalledProcessError:
            return None
    return _cached(key, fetch)


def merge_pr(pr_number: int, repo_name: str | None = None) -> None:
    """Merge a PR by number using a merge commit (preserves history)."""
    r = _r(repo_name)
    _run("pr", "merge", str(pr_number), "--repo", r, "--merge")
    invalidate(f"pr:{r}:")
    invalidate(f"pr_head:{r}:")
    invalidate(f"pr_base:{r}:")


def repo_config() -> dict:
    return {
        "repo": repo(),
        "default_branch": os.environ.get("GITHUB_DEFAULT_BRANCH", "main"),
    }


def _mirror_is_complete() -> bool:
    """True when the paginated full-history bootstrap has run (marker v2).

    Reads that need the COMPLETE issue history (e.g. old sprint summaries) may
    only trust the mirror after the paginated crawl; a partial (pre-v2) mirror
    would make finished sprints "unfinish".
    """
    if not os.environ.get("DB_PATH"):
        return False
    try:
        import db
        return db.is_bootstrap_complete()
    except Exception:
        return False


def list_summary_issues(repo_name: str | None = None) -> list[dict]:
    """All sprint-summary-labeled issues, any state, as {number,title,url}.

    Mirror-backed once the full-history bootstrap has completed (zero quota);
    until then falls back to a cached gh call (see _TTL_BY_PREFIX) — this was
    previously an uncached GraphQL query on the board/nav hot path.
    """
    r = _r(repo_name)
    if _mirror_is_complete():
        mirror = _mirror_issues(r)
        if mirror is not None:
            return [
                {"number": i["number"], "title": i.get("title", ""), "url": i.get("url", "")}
                for i in mirror
                if any(isinstance(lbl, dict) and lbl.get("name") == "sprint-summary"
                       for lbl in i.get("labels") or [])
            ]
    key = f"summary_issues:{r}"
    def fetch():
        return _json(
            "issue", "list", "--repo", r,
            "--label", "sprint-summary", "--state", "all",
            "--json", "number,title,url", "--limit", "200",
        )
    return _cached(key, fetch)


def list_open_uat_issues(repo_name: str | None = None, sprint: int | None = None) -> list[dict]:
    """List open issues labelled UAT, optionally filtered to sprint-N."""
    r = _r(repo_name)
    mirror = _mirror_issues(r)
    if mirror is not None:
        out = []
        for iss in mirror:
            if iss.get("state") != "open":
                continue
            names = {lbl.get("name") for lbl in iss.get("labels") or [] if isinstance(lbl, dict)}
            if "UAT" not in names:
                continue
            if sprint is not None and f"sprint-{sprint}" not in names:
                continue
            out.append({"number": iss["number"], "title": iss.get("title", ""),
                        "url": iss.get("url", "")})
        return out
    args = [
        "issue", "list", "--repo", r,
        "--label", "UAT",
        "--state", "open",
        "--json", "number,title,url",
        "--limit", "200",
    ]
    if sprint is not None:
        args += ["--label", f"sprint-{sprint}"]
    return _json(*args)


def list_open_uat_issues_by_sprint_label(sprint_label: str, repo_name: str | None = None) -> list[dict]:
    """List open UAT issues for a sprint label, including child labels (sprint-N.1, .2, .3).

    Signing off sprint-1022 includes tickets labeled sprint-1022.1, sprint-1022.2, etc.

    Also includes open Sprint Executive Summary issues for this sprint (and children).
    Those carry ``sprint-summary``/``docs`` labels — NOT ``sprint-N`` — so the
    sprint number is parsed from the title (same contract as
    ``startup._finished_sprint_summaries``). Without this, sign-off orphans the
    summary on the board (issue #2305 AC5).
    """
    import re

    summary_title_re = re.compile(r"^Sprint (\d+(?:\.\d+)*)\s+Executive Summary$")

    def _label_match(names: set[str]) -> bool:
        return sprint_label in names or any(
            n.startswith(sprint_label + ".") for n in names
        )

    def _summary_match(title: str, names: set[str]) -> bool:
        # Prefer the documented summary labels, but title is authoritative.
        m = summary_title_re.match(title or "")
        if not m:
            return False
        summary_label = f"sprint-{m.group(1)}"
        if not (
            summary_label == sprint_label
            or summary_label.startswith(sprint_label + ".")
        ):
            return False
        # Open summary issues are usually sprint-summary/docs; the AC5 test also
        # models them with UAT. Accept either so a summary is never left orphaned.
        return bool(names & {"sprint-summary", "docs", "documentation", "UAT"})

    def _to_row(iss: dict) -> dict:
        return {
            "number": iss["number"],
            "title": iss.get("title", ""),
            "url": iss.get("url", ""),
        }

    r = _r(repo_name)
    mirror = _mirror_issues(r)
    if mirror is not None:
        out = []
        seen: set[int] = set()
        for iss in mirror:
            if iss.get("state") != "open":
                continue
            names = {
                lbl.get("name")
                for lbl in iss.get("labels") or []
                if isinstance(lbl, dict)
            }
            title = iss.get("title", "") or ""
            is_uat_ticket = "UAT" in names and _label_match(names)
            is_summary = _summary_match(title, names)
            if not (is_uat_ticket or is_summary):
                continue
            num = iss["number"]
            if num in seen:
                continue
            seen.add(num)
            out.append(_to_row(iss))
        return out

    # Fallback: two list calls — UAT tickets + summary-labeled issues — then
    # filter locally. Avoids requiring the sprint-N label on summaries.
    uat_issues = _json(
        "issue", "list", "--repo", r,
        "--label", "UAT",
        "--state", "open",
        "--json", "number,title,url,labels",
        "--limit", "200",
    )
    try:
        summary_issues = _json(
            "issue", "list", "--repo", r,
            "--label", "sprint-summary",
            "--state", "open",
            "--json", "number,title,url,labels",
            "--limit", "200",
        )
    except Exception:
        summary_issues = []

    out = []
    seen: set[int] = set()
    for iss in list(uat_issues) + list(summary_issues):
        names = {
            lbl.get("name")
            for lbl in iss.get("labels") or []
            if isinstance(lbl, dict)
        }
        title = iss.get("title", "") or ""
        is_uat_ticket = "UAT" in names and _label_match(names)
        is_summary = _summary_match(title, names)
        if not (is_uat_ticket or is_summary):
            continue
        num = iss["number"]
        if num in seen:
            continue
        seen.add(num)
        out.append(_to_row(iss))
    return out


def list_open_sprint_labelled_issues(sprint_label: str, repo_name: str | None = None) -> list[dict]:
    """All open issues labelled ``sprint-N`` or ``sprint-N.x`` (any status), with label names.

    Sprint Executive Summary issues are excluded: they are closed by the
    sign-off/finish flow, never moved to the backlog (#3070).
    """
    import re

    summary_re = re.compile(r"^Sprint \d+(?:\.\d+)* Executive Summary$")
    r = _r(repo_name)
    rows = _mirror_issues(r)
    if rows is None:
        rows = _json(
            "issue", "list", "--repo", r, "--state", "open",
            "--json", "number,title,url,labels,state", "--limit", "500",
        )
    out = []
    for iss in rows:
        if iss.get("state", "open") != "open":
            continue
        names = {l.get("name") for l in iss.get("labels") or [] if isinstance(l, dict)}
        matched = sorted(n for n in names if n == sprint_label or (n or "").startswith(sprint_label + "."))
        if not matched or summary_re.match(iss.get("title", "") or ""):
            continue
        out.append({
            "number": iss["number"], "title": iss.get("title", ""), "url": iss.get("url", ""),
            "labels": sorted(n for n in names if n), "sprint_labels": matched,
            "createdAt": iss.get("createdAt") or iss.get("created_at") or "",
        })
    return out


def move_to_backlog(issue_id: int, remove: list[str], needs_rework: bool = False,
                    repo_name: str | None = None):
    """Strip sprint/status labels and label the ticket backlog + follow-up. Never closes (#3070)."""
    add = ["backlog", "follow-up"] + (["needs-rework"] if needs_rework else [])
    drop = [l for l in remove if l not in add]
    update_labels(issue_id, add=add, remove=drop, repo_name=repo_name)


# ── write operations ──────────────────────────────────────────────────────────

def _state_machine():
    """Lazy import of state_machine — avoids circular imports at module load."""
    import sys as _sys
    from pathlib import Path as _Path
    _sm_dir = str(_Path(__file__).parent.parent.parent / "services" / "sprint_manager")
    if _sm_dir not in _sys.path:
        _sys.path.insert(0, _sm_dir)
    import state_machine as _sm  # noqa: PLC0415
    return _sm


def _fetch_current_labels(issue_id: int, r: str) -> frozenset:
    """Fetch current labels from GitHub via _run (interceptable by tests)."""
    try:
        raw = _run("api", f"repos/{r}/issues/{issue_id}")
        data = json.loads(raw)
        return frozenset(lbl["name"] for lbl in data.get("labels", []))
    except Exception:
        return frozenset()


def approve_issue(issue_id: int, repo_name: str | None = None):
    sm = _state_machine()
    r = _r(repo_name)

    current = _fetch_current_labels(issue_id, r)
    desired = frozenset({"UAT-approved"})
    current_status = sm.STATUS_LABELS & current
    to_remove = current_status - desired
    to_add = desired - current_status

    # Only check the STATUS_LABELS being removed — UAT-approved is a terminal
    # label applied outside transition() and is not in RUN_MUTABLE_LABELS.
    sm.assert_run_mutable(frozenset(), to_remove)

    if to_add or to_remove:
        cmd = ["issue", "edit", str(issue_id), "--repo", r]
        for lbl in sorted(to_add):
            cmd += ["--add-label", lbl]
        for lbl in sorted(to_remove):
            cmd += ["--remove-label", lbl]
        _run(*cmd)

    _run("issue", "close", str(issue_id), "--repo", r, "--reason", "completed")

    sm._write_ticket_status(issue_id, "UAT_APPROVED", "uat-approve", None)
    sm._invalidate_mirror_issue(r, issue_id)
    sm._log_transition(issue_id, current_status, desired, "uat-approve", None)

    invalidate(f"issues:{r}:")
    invalidate(f"latest_sprint:{r}")
    invalidate(f"recent_closed:{r}")
    invalidate(f"open_issues:{r}")


def reject_issue(issue_id: int, reason: str, repo_name: str | None = None):
    sm = _state_machine()
    r = _r(repo_name)

    current = _fetch_current_labels(issue_id, r)
    desired = sm.STATE_LABELS[sm.TicketState.NEEDS_REWORK]  # frozenset({"needs-rework"})
    current_status = sm.STATUS_LABELS & current
    to_remove = current_status - desired
    to_add = desired - current_status

    sm.assert_run_mutable(to_add, to_remove)

    _run("issue", "reopen", str(issue_id), "--repo", r)

    if to_add or to_remove:
        cmd = ["issue", "edit", str(issue_id), "--repo", r]
        for lbl in sorted(to_add):
            cmd += ["--add-label", lbl]
        for lbl in sorted(to_remove):
            cmd += ["--remove-label", lbl]
        _run(*cmd)

    _run("issue", "comment", str(issue_id), "--repo", r,
         "--body", f"❌ **Rejected:** {reason}")

    sm._write_ticket_status(issue_id, sm.TicketState.NEEDS_REWORK.name, "uat-reject", reason)
    sm._invalidate_mirror_issue(r, issue_id)
    sm._log_transition(issue_id, current_status, desired, "uat-reject", reason)

    invalidate(f"issues:{r}:")
    invalidate(f"recent_closed:{r}")
    invalidate(f"open_issues:{r}")


def search_issues_by_title(title: str, repo_name: str | None = None) -> list[dict]:
    """Search for issues matching *title* exactly (open or closed).

    Uses ``gh issue list --search <title> --state all`` as specified by AC-6.
    Returns a (possibly empty) list of matching issue dicts.
    """
    r = _r(repo_name)
    try:
        results = _json(
            "issue", "list", "--repo", r,
            "--search", title,
            "--state", "all",
            "--json", "number,title,url,state",
            "--limit", "50",
        )
        # Exact-title filter: gh --search is fuzzy, so we narrow to exact matches
        return [i for i in results if i.get("title") == title]
    except subprocess.CalledProcessError:
        return []


def create_issue(title: str, body: str, labels: list[str],
                 repo_name: str | None = None,
                 milestone: str | None = None) -> tuple[int, str]:
    r = _r(repo_name)
    args = [
        "issue", "create", "--repo", r,
        "--title", title, "--body", body,
        "--label", ",".join(labels),
    ]
    # `gh issue create --milestone` resolves a milestone by title; only pass it
    # when one was chosen so an empty selection leaves the issue unassigned
    # (issue #879 AC5).
    if milestone:
        args += ["--milestone", milestone]
    url = _run(*args)
    number = int(url.rstrip("/").split("/")[-1])
    _mirror_created_issue(r, number, title, body, labels, url)
    invalidate_issue_lists(r)
    invalidate(f"latest_sprint:{r}")
    return number, url


def invalidate_issue_lists(repo: str) -> None:
    """Drop every in-memory issue list for *repo*."""
    for prefix in ("issues:", "open_issues:", "open_issues_body:", "all_open_issues:"):
        invalidate(f"{prefix}{repo}")


def _mirror_created_issue(repo: str, number: int, title: str, body: str,
                          labels: list[str], url: str) -> None:
    """Write a new issue through to the mirror so the board shows it at once.

    Skipped when the mirror has no rows: one row would look like a full mirror.
    """
    from ticket_sink import is_dry_run  # noqa: PLC0415
    if is_dry_run() or _mirror_issues(repo) is None:
        return
    try:
        import db  # noqa: PLC0415
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        db.upsert_issues(repo, [{
            "number": number, "title": title, "body": body, "url": url,
            "state": "open", "labels": [{"name": n} for n in labels],
            "assignees": [], "createdAt": now, "updatedAt": now,
        }])
    except Exception:
        pass  # the next background sync picks it up



def milestone_view(issue: dict) -> dict | None:
    """Shrink a gh issue's milestone object to the {number, title} the UI needs.

    Returns None for an unassigned issue so chips/filters can branch on falsiness
    (issue #879 AC5/AC6/AC7).
    """
    ms = issue.get("milestone")
    if not ms:
        return None
    return {"number": ms.get("number"), "title": ms.get("title")}


def list_labels(repo_name: str | None = None) -> list[dict]:
    """Return all labels in the repo as [{"name": ..., "color": ...}, ...]."""
    r = _r(repo_name)
    key = f"labels:{r}"

    def fetch():
        raw = _json("label", "list", "--repo", r, "--json", "name,color", "--limit", "100")
        return [{"name": lbl["name"], "color": lbl["color"]} for lbl in raw]

    return _cached(key, fetch)


def add_comment(issue_id: int, body: str, repo_name: str | None = None):
    r = _r(repo_name)
    _run("issue", "comment", str(issue_id), "--repo", r, "--body", body)
    invalidate(f"test_report:{r}:{issue_id}")


def update_labels(issue_id: int, add: list[str], remove: list[str],
                  repo_name: str | None = None):
    r = _r(repo_name)
    cmd = ["issue", "edit", str(issue_id), "--repo", r]
    for lbl in add:
        cmd += ["--add-label", lbl]
    for lbl in remove:
        cmd += ["--remove-label", lbl]
    _run(*cmd)
    invalidate(f"issues:{r}:")


def close_issue(issue_id: int, repo_name: str | None = None, reason: str | None = None):
    r = _r(repo_name)
    cmd = ["issue", "close", str(issue_id), "--repo", r]
    if reason:
        cmd += ["--reason", reason]
    _run(*cmd)
    invalidate(f"issues:{r}:")
    invalidate(f"latest_sprint:{r}")


def reopen_issue(issue_id: int, repo_name: str | None = None):
    r = _r(repo_name)
    _run("issue", "reopen", str(issue_id), "--repo", r)
    invalidate(f"issues:{r}:")
    invalidate(f"latest_sprint:{r}")


def update_issue_body(issue_id: int, body: str, repo_name: str | None = None):
    import tempfile
    r = _r(repo_name)
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False,
                                     encoding="utf-8") as tf:
        tmp = Path(tf.name)
        tf.write(body)
    try:
        _run("issue", "edit", str(issue_id), "--repo", r, "--body-file", str(tmp))
    finally:
        try:
            tmp.unlink()
        except Exception:
            pass
    invalidate(f"issues:{r}:")


# ── milestone operations (issue #878) ────────────────────────────────────────

def list_milestones(repo_name: str | None = None, state: str = "all") -> list[dict]:
    """Return milestones, mirror-backed with live gh fallback (issue #1784).

    Mirror path: db.get_mirrored_milestones — zero gh subprocesses when the
    mirror is populated (synced every 60 s by github_milestones.py).
    Live fallback: gh api REST paginate when the mirror is empty.
    Return shape: GitHub-shaped dicts with due_on field; consumers that expect
    the legacy dueOn field (e.g. active_milestone) already accept both.
    """
    r = _r(repo_name)
    mirrored = _mirror_milestones(r, state)
    if mirrored:
        return mirrored
    key = f"milestones:{r}:{state}"
    def fetch():
        return _json(
            "api", f"repos/{r}/milestones",
            "--paginate", "-X", "GET",
            "-f", f"state={state}", "-f", "per_page=100",
        ) or []
    return _cached(key, fetch)


def list_issues_with_milestone(repo_name: str | None = None) -> list[dict]:
    """Return all issues (open and closed) that belong to any milestone.

    Backed by the mirror when available; falls back to the gh CLI.
    """
    r = _r(repo_name)
    mirror = _mirror_issues(r)
    if mirror is not None:
        return [i for i in mirror if i.get("milestone")]
    return _json(
        "issue", "list", "--repo", r,
        "--state", "all",
        "--json", "number,title,labels,state,milestone",
        "--limit", "500",
    )


def create_milestone(title: str, description: str = "",
                     due_on: str | None = None,
                     repo_name: str | None = None) -> dict:
    """Create a new GitHub milestone and return its dict."""
    r = _r(repo_name)
    args = ["api", f"repos/{r}/milestones", "--method", "POST",
            "-f", f"title={title}", "-f", f"description={description}"]
    if due_on:
        args += ["-f", f"due_on={due_on}"]
    return _json(*args)


def update_milestone(number: int, fields: dict,
                     repo_name: str | None = None) -> dict:
    """PATCH a milestone's fields (title, description, due_on, state)."""
    r = _r(repo_name)
    args = ["api", f"repos/{r}/milestones/{number}", "--method", "PATCH"]
    for k, v in fields.items():
        args += ["-f", f"{k}={v}"]
    return _json(*args)


def set_milestone_state(number: int, state: str,
                        repo_name: str | None = None) -> dict:
    """Open or close a milestone by setting its state field."""
    return update_milestone(number, {"state": state}, repo_name=repo_name)


# ── test report ───────────────────────────────────────────────────────────────

def get_test_report(issue_id: int, repo_name: str | None = None) -> dict:
    """Return parsed test report from the most recent tester comment, plus UAT steps from the ticket body."""
    r = _r(repo_name)
    key = f"test_report:{r}:{issue_id}"

    def fetch():
        data     = _json("issue", "view", str(issue_id), "--repo", r,
                         "--json", "number,body,comments")
        body     = data.get("body") or ""
        comments = data.get("comments") or []

        report_comment = None
        for c in reversed(comments):
            if "## Acceptance Criteria Results" in (c.get("body") or ""):
                report_comment = c
                break

        uat_steps = _parse_uat_steps(body)

        if report_comment is None:
            return {"found": False, "uat_steps": uat_steps}

        parsed = _parse_report_body(report_comment["body"])
        parsed["found"]       = True
        parsed["uat_steps"]   = uat_steps
        parsed["comment_url"] = report_comment.get("url", "")
        parsed["created_at"]  = report_comment.get("createdAt", "")
        return parsed

    return _cached(key, fetch)


def _parse_uat_steps(issue_body: str) -> list[dict]:
    steps: list[dict] = []
    in_section = False
    step_re    = re.compile(r"^\s*(\d+)\.\s+(.+)")
    for line in issue_body.splitlines():
        if re.match(r"^#+\s+UAT Test Steps", line):
            in_section = True
            continue
        if in_section and re.match(r"^#+\s+", line):
            break
        if in_section:
            m = step_re.match(line)
            if m:
                steps.append({"num": int(m.group(1)), "text": m.group(2).strip()})
    return steps


def _parse_report_body(body: str) -> dict:
    """Split a test report comment on ## headers and parse each section."""
    sections: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []

    for line in body.splitlines():
        h2 = re.match(r"^## (.+)", line)
        if h2:
            if current is not None:
                sections[current] = "\n".join(buf).strip()
            current = h2.group(1).strip()
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf).strip()

    criteria = _parse_criteria_section(sections.get("Acceptance Criteria Results", ""))
    uat_results = _parse_uat_results_section(sections.get("UAT Step Results", ""))
    overall_status, counts = _parse_summary_section(sections.get("Summary", ""))

    return {
        "criteria":       criteria,
        "uat_results":    uat_results,
        "overall_status": overall_status,
        "counts":         counts,
    }


def _parse_criteria_section(text: str) -> list[dict]:
    items = []
    for line in text.splitlines():
        m = re.match(r"^\s*-\s+\[([ x])\]\s+(.+?)\s+[—\-–]\s+(.+)", line)
        if not m:
            continue
        result = m.group(3).strip()
        status = "pass" if "✅" in result else "fail" if "❌" in result else "manual"
        items.append({"text": m.group(2).strip(), "status": status, "result": result})
    return items


def _parse_uat_results_section(text: str) -> list[dict]:
    items = []
    for line in text.splitlines():
        m = re.match(r"^\s*(\d+)\.\s+(.+?)\s+[—\-–]\s+(.+)", line)
        if not m:
            continue
        result = m.group(3).strip()
        status = "pass" if "✅" in result else "fail" if "❌" in result else "manual"
        items.append({"num": int(m.group(1)), "text": m.group(2).strip(),
                      "status": status, "result": result})
    return items


def _parse_summary_section(text: str) -> tuple[str, dict]:
    status_m = re.search(r"Status:\s*(\S+)", text)
    counts_m = re.search(r"Passed:\s*(\d+)\s*/\s*Failed:\s*(\d+)\s*/\s*Manual:\s*(\d+)", text)
    status = status_m.group(1) if status_m else "UNKNOWN"
    counts: dict = {}
    if counts_m:
        counts = {
            "passed": int(counts_m.group(1)),
            "failed": int(counts_m.group(2)),
            "manual": int(counts_m.group(3)),
        }
    return status, counts
