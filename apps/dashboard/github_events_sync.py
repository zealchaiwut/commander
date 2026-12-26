"""GitHub Events API poller — syncs recent repo events into the events table.

Also hosts the issues-mirror sync loop (issue #756): the dashboard read model is
the local DB, so repo issues are mirrored into the `issues` table via
ETag-conditional polling.  Unchanged polls return HTTP 304 and consume zero
rate-limit quota; changed polls return 200 and upsert the mirror.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

POLL_PAGE_SIZE = 300       # upper bound on events processed per poll call
RATE_LIMIT_THRESHOLD = int(__import__("os").environ.get("COMMANDER_RATE_LIMIT_THRESHOLD", "100"))  # skip poll below this many remaining calls
MATCH_WINDOW_SECS = 300    # ±5 min window for action_id matching

_SUPPORTED_TYPES = {"IssuesEvent", "CreateEvent", "PullRequestEvent"}


def _handle_disk_io(exc: Exception, db_module) -> None:
    """Lazy-import shim extracted from the issues-sync loop (issue #2173).

    Calls db_module.handle_runtime_disk_io_error(exc). When db_module is None
    (test injection path), imports the real `db` module first.
    """
    _db = db_module
    if _db is None:
        import db as _db  # type: ignore[assignment]  # noqa: PLC0415
    _db.handle_runtime_disk_io_error(exc)


def _get_gh_token() -> str:
    r = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True)
    return r.stdout.strip()


def _fetch_events(owner: str, repo: str, per_page: int = 100) -> tuple[list[dict], dict]:
    """Fetch repo events from GitHub API. Returns (events_list, rate_info_dict)."""
    token = _get_gh_token()
    url = f"https://api.github.com/repos/{owner}/{repo}/events"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    resp = httpx.get(url, headers=headers, params={"per_page": per_page}, timeout=15.0)

    rate_info = {
        "remaining": int(resp.headers.get("X-RateLimit-Remaining", 999)),
        "reset": resp.headers.get("X-RateLimit-Reset", ""),
    }

    resp.raise_for_status()
    return resp.json(), rate_info


def _parse_event(gh_event: dict) -> Optional[dict]:
    """Map a GitHub event to our events schema dict. Returns None if unsupported."""
    etype = gh_event.get("type", "")
    actor = (gh_event.get("actor") or {}).get("login", "unknown")
    payload = gh_event.get("payload") or {}
    gh_id = str(gh_event.get("id", ""))
    created_at = gh_event.get("created_at", "")

    if etype == "IssuesEvent":
        action = payload.get("action", "")
        issue = payload.get("issue") or {}
        issue_num = issue.get("number")
        target = f"#{issue_num}" if issue_num is not None else ""
        detail: dict = {"github_event_id": gh_id, "action": action}

        if action == "opened":
            ev_type = "issue_opened"
        elif action == "closed":
            ev_type = "issue_closed"
        elif action in ("labeled", "unlabeled"):
            ev_type = "label_added" if action == "labeled" else "label_removed"
            label = payload.get("label") or {}
            detail["label_name"] = label.get("name", "")
            detail["label_color"] = label.get("color", "")
        else:
            return None

        return {"type": ev_type, "actor": actor, "target": target,
                "detail": detail, "timestamp": created_at}

    if etype == "CreateEvent":
        if payload.get("ref_type") != "branch":
            return None
        ref = payload.get("ref", "")
        detail = {"github_event_id": gh_id, "ref": ref}
        return {"type": "branch_created", "actor": actor, "target": ref,
                "detail": detail, "timestamp": created_at}

    if etype == "PullRequestEvent":
        action = payload.get("action", "")
        pr = payload.get("pull_request") or {}
        head_ref = (pr.get("head") or {}).get("ref", "")
        base_ref = (pr.get("base") or {}).get("ref", "")
        merged = bool(pr.get("merged", False))
        pr_num = pr.get("number")
        target = f"PR#{pr_num}" if pr_num is not None else ""
        detail = {"github_event_id": gh_id, "head": head_ref, "base": base_ref}

        if action == "opened":
            ev_type = "pr_opened"
        elif action == "closed" and merged:
            ev_type = "pr_merged"
            detail["merged"] = True
        else:
            return None

        return {"type": ev_type, "actor": actor, "target": target,
                "detail": detail, "timestamp": created_at}

    return None


def _find_action_id(
    conn,
    project: str,
    target: str,
    timestamp_str: str,
    window_secs: int = MATCH_WINDOW_SECS,
) -> Optional[str]:
    """Find action_id from an existing Commander event matching target within time window."""
    try:
        ts = datetime.fromisoformat(timestamp_str.rstrip("Z")).replace(tzinfo=timezone.utc)
        lo = (ts - timedelta(seconds=window_secs)).strftime("%Y-%m-%dT%H:%M:%S")
        hi = (ts + timedelta(seconds=window_secs)).strftime("%Y-%m-%dT%H:%M:%S")
        ts_str = ts.strftime("%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None

    row = conn.execute(
        """SELECT action_id FROM events
           WHERE project = ? AND target = ? AND source != 'github'
             AND action_id IS NOT NULL
             AND timestamp BETWEEN ? AND ?
           ORDER BY ABS(CAST(strftime('%s', timestamp) AS INTEGER) - CAST(strftime('%s', ?) AS INTEGER))
           LIMIT 1""",
        (project, target, lo, hi, ts_str),
    ).fetchone()

    return row["action_id"] if row else None


def _normalise_ts(ts: str) -> str:
    """Strip Z suffix and return YYYY-MM-DDTHH:MM:SS."""
    try:
        return datetime.fromisoformat(ts.rstrip("Z")).strftime("%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")


def sync_github_events(
    project: str,
    repo: str,
    db_module=None,
) -> dict:
    """Poll GitHub Events API and upsert into events table.

    Returns dict with keys: synced, skipped, rate_limited, and optionally error.
    Does not paginate beyond one page to respect rate limits.
    """
    if db_module is None:
        import db as db_module  # type: ignore[assignment]

    if "/" in repo:
        owner, repo_name = repo.split("/", 1)
    else:
        owner, repo_name = repo, repo

    try:
        events, rate_info = _fetch_events(owner, repo_name, per_page=100)
    except Exception as exc:
        logger.warning("GitHub events fetch failed for %s: %s", repo, exc)
        return {"synced": 0, "skipped": 0, "rate_limited": False, "error": str(exc)}

    remaining = rate_info.get("remaining", 999)
    if remaining < RATE_LIMIT_THRESHOLD:
        reset_ts = rate_info.get("reset", "unknown")
        logger.warning(
            "GitHub rate limit low (%d remaining), skipping poll. Reset at %s",
            remaining,
            reset_ts,
        )
        return {"synced": 0, "skipped": 0, "rate_limited": True}

    synced = 0
    skipped = 0

    with db_module.get_conn() as conn:
        for gh_event in events[:POLL_PAGE_SIZE]:
            parsed = _parse_event(gh_event)
            if parsed is None:
                continue

            gh_id = parsed["detail"]["github_event_id"]

            existing = conn.execute(
                "SELECT id FROM events "
                "WHERE project = ? AND source = 'github' "
                "AND json_extract(detail, '$.github_event_id') = ?",
                (project, gh_id),
            ).fetchone()
            if existing:
                skipped += 1
                continue

            action_id = _find_action_id(conn, project, parsed["target"], parsed["timestamp"])
            ts = _normalise_ts(parsed["timestamp"])

            # TODO: Bot-identity attribution is not yet handled — when agents act under
            # the user's GitHub token, actor.login reflects the user's identity rather
            # than the agent. Deferred for a future ticket.
            conn.execute(
                """INSERT INTO events
                   (project, timestamp, source, actor, type, target, action_id, detail)
                   VALUES (?, ?, 'github', ?, ?, ?, ?, ?)""",
                (
                    project,
                    ts,
                    parsed["actor"],
                    parsed["type"],
                    parsed["target"],
                    action_id,
                    json.dumps(parsed["detail"]),
                ),
            )
            synced += 1

        conn.commit()

    return {"synced": synced, "skipped": skipped, "rate_limited": False}


# ── Issues mirror sync (issue #756) ───────────────────────────────────────────

ISSUES_PER_PAGE = 100
DEFAULT_SYNC_INTERVAL = 60  # seconds; AC requires default <= 60


def get_sync_interval() -> int:
    """Resolve the issues-mirror sync interval from SYNC_INTERVAL_SECONDS.

    Defaults to DEFAULT_SYNC_INTERVAL (<= 60 s). A non-positive or non-integer
    value falls back to the default.
    """
    raw = os.environ.get("SYNC_INTERVAL_SECONDS", "").strip()
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_SYNC_INTERVAL
    if value <= 0:
        return DEFAULT_SYNC_INTERVAL
    return value


def _normalise_issue(item: dict) -> dict:
    """Map a GitHub REST issue object to the gh-CLI-shaped dict the mirror stores."""
    return {
        "number": item.get("number"),
        "title": item.get("title", ""),
        "state": item.get("state", ""),
        "labels": [
            {"name": lbl.get("name", ""), "color": lbl.get("color", "")}
            for lbl in (item.get("labels") or [])
        ],
        "assignees": [
            {"login": a.get("login", "")} for a in (item.get("assignees") or [])
        ],
        "url": item.get("html_url", ""),
        "createdAt": item.get("created_at", ""),
        "updatedAt": item.get("updated_at", ""),
        "body": item.get("body", "") or "",
        # Milestone (issue #877): capture number + title from the REST payload so
        # the mirrored issue carries it without a follow-up GitHub call.
        "milestone": _milestone_ref(item.get("milestone")),
    }


def _milestone_ref(ms: Optional[dict]) -> Optional[dict]:
    """Reduce a REST milestone object to the {number, title} ref the mirror stores."""
    if not ms:
        return None
    return {"number": ms.get("number"), "title": ms.get("title", "")}


def _parse_next_link(link_header: str) -> Optional[str]:
    """Return the 'next' URL from a GitHub Link header, or None if absent."""
    if not link_header:
        return None
    for part in link_header.split(","):
        m = re.match(r'\s*<([^>]+)>\s*;\s*rel="next"', part.strip())
        if m:
            return m.group(1)
    return None


def _fetch_issues_conditional(
    owner: str,
    repo: str,
    etag: Optional[str] = None,
    per_page: int = ISSUES_PER_PAGE,
) -> tuple[int, Optional[list[dict]], Optional[str], dict]:
    """Conditionally fetch repo issues using an ETag, following Link pagination.

    First page uses ETag/If-None-Match (issue #756 conditional strategy). 304 →
    early exit (mirror is current). 200 → collect items, then follow Link:
    rel="next" across remaining pages unconditionally until exhausted. Returns
    (status_code, all_issues_or_None, first_page_etag, rate_info).
    """
    token = _get_gh_token()
    base_url = f"https://api.github.com/repos/{owner}/{repo}/issues"
    base_headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    # First page: conditional request with ETag so an unchanged result costs zero quota.
    first_page_headers = dict(base_headers)
    if etag:
        first_page_headers["If-None-Match"] = etag

    # sort=updated so ANY recently-touched issue (a label change on an old
    # ticket included) surfaces in page 1; the default created-sort never shows
    # updates to issues older than the newest `per_page`.
    resp = httpx.get(
        base_url,
        headers=first_page_headers,
        params={"state": "all", "per_page": per_page,
                "sort": "updated", "direction": "desc"},
        timeout=15.0,
    )

    rate_info = {
        "remaining": int(resp.headers.get("X-RateLimit-Remaining", 999)),
        "reset": resp.headers.get("X-RateLimit-Reset", ""),
    }
    new_etag = resp.headers.get("ETag") or etag

    if resp.status_code == 304:
        return 304, None, new_etag, rate_info

    resp.raise_for_status()
    # The issues endpoint also returns PRs; exclude them from the mirror.
    all_items = [it for it in resp.json() if "pull_request" not in it]

    # Follow Link: rel="next" for subsequent pages (unconditional — no ETag).
    next_url = _parse_next_link(resp.headers.get("Link", ""))
    while next_url:
        page_resp = httpx.get(next_url, headers=base_headers, timeout=15.0)
        page_resp.raise_for_status()
        all_items.extend(it for it in page_resp.json() if "pull_request" not in it)
        rate_info = {
            "remaining": int(page_resp.headers.get("X-RateLimit-Remaining", 999)),
            "reset": page_resp.headers.get("X-RateLimit-Reset", ""),
        }
        next_url = _parse_next_link(page_resp.headers.get("Link", ""))

    return 200, all_items, new_etag, rate_info


def sync_issues_mirror(repo: str, db_module=None) -> dict:
    """Poll repo issues with an ETag and upsert the local mirror (issue #756).

    200 -> upsert mirror and store the new ETag. 304 -> no-op (mirror and ETag
    preserved). Returns a dict with keys: status, synced, rate_limited, and
    optionally error.
    """
    if db_module is None:
        import db as db_module  # type: ignore[assignment]

    if "/" in repo:
        owner, repo_name = repo.split("/", 1)
    else:
        owner, repo_name = repo, repo

    etag_key = f"issues:{repo}"
    etag = db_module.get_sync_etag(etag_key)

    try:
        status, items, new_etag, rate_info = _fetch_issues_conditional(
            owner, repo_name, etag
        )
    except Exception as exc:
        logger.warning("issues mirror fetch failed for %s: %s", repo, exc)
        return {"status": 0, "synced": 0, "rate_limited": False, "error": str(exc)}

    if status == 304:
        logger.info("issues mirror %s: 304 Not Modified (zero quota)", repo)
        return {"status": 304, "synced": 0, "rate_limited": False}

    normalised = [_normalise_issue(it) for it in (items or [])]
    db_module.upsert_issues(repo, normalised)
    if new_etag:
        db_module.set_sync_etag(etag_key, new_etag)

    logger.info("issues mirror %s: 200, upserted %d issues", repo, len(normalised))
    return {"status": 200, "synced": len(normalised), "rate_limited": False}


# Hard cap on full-sync pagination: 50 pages × 100 = 5,000 issues per repo.
FULL_SYNC_MAX_PAGES = 50


def full_sync_issues_mirror(repo: str, db_module=None) -> dict:
    """Crawl ALL pages of a repo's issues into the mirror (bootstrap only).

    The incremental ETag poll covers one page of the most recently updated
    issues, so the bootstrap must walk the complete history once — otherwise
    old issues (e.g. early sprint summaries) never enter the mirror. REST only;
    stops early if the rate budget runs low.
    """
    if db_module is None:
        import db as db_module  # type: ignore[assignment]

    if "/" in repo:
        owner, repo_name = repo.split("/", 1)
    else:
        owner, repo_name = repo, repo

    token = _get_gh_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    url = f"https://api.github.com/repos/{owner}/{repo_name}/issues"

    total = 0
    for page in range(1, FULL_SYNC_MAX_PAGES + 1):
        resp = httpx.get(
            url, headers=headers,
            params={"state": "all", "per_page": ISSUES_PER_PAGE, "page": page,
                    "sort": "created", "direction": "asc"},
            timeout=15.0,
        )
        resp.raise_for_status()
        remaining = int(resp.headers.get("X-RateLimit-Remaining", 999))
        items = [it for it in resp.json() if "pull_request" not in it]
        if items:
            db_module.upsert_issues(repo, [_normalise_issue(it) for it in items])
            total += len(items)
        if len(resp.json()) < ISSUES_PER_PAGE:
            break
        if remaining < RATE_LIMIT_THRESHOLD:
            logger.warning(
                "full sync %s: stopping at page %d — rate budget low (%d left)",
                repo, page, remaining,
            )
            return {"status": 200, "synced": total, "rate_limited": True}

    logger.info("issues full sync %s: %d issue(s) mirrored", repo, total)
    return {"status": 200, "synced": total, "rate_limited": False}


# How often (in sync-loop sweeps) to run the open-set reconcile. The incremental
# poll already captures most closures via sort=updated; the reconcile is a slower
# safety net for closures it missed, so it need not run every sweep.
RECONCILE_EVERY_SWEEPS = int(os.environ.get("MIRROR_RECONCILE_EVERY_SWEEPS", "20"))


def _fetch_open_issue_numbers(owner: str, repo_name: str) -> set[int]:
    """Return the set of currently-open issue numbers on GitHub (REST, paginated).

    Excludes PRs. Raises on HTTP error so the caller can skip the reconcile and
    leave the mirror untouched rather than mass-closing on a transient failure.
    """
    token = _get_gh_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    url = f"https://api.github.com/repos/{owner}/{repo_name}/issues"
    open_nums: set[int] = set()
    for page in range(1, FULL_SYNC_MAX_PAGES + 1):
        resp = httpx.get(
            url, headers=headers,
            params={"state": "open", "per_page": ISSUES_PER_PAGE, "page": page,
                    "sort": "created", "direction": "asc"},
            timeout=15.0,
        )
        resp.raise_for_status()
        payload = resp.json()
        open_nums.update(
            it["number"] for it in payload if "pull_request" not in it
        )
        if len(payload) < ISSUES_PER_PAGE:
            break
    return open_nums


def reconcile_closed_issues(repo: str, db_module=None) -> dict:
    """Mark mirror rows closed when GitHub no longer reports them open (#756).

    The incremental ETag poll can miss a closure (sync down, rate-limited, or the
    issue paged off the recently-updated window), leaving a stale `open` row that
    keeps a finished sprint on the board. This diffs the mirror's open set against
    GitHub's live open set and closes the difference. Returns {reconciled: N} or
    {error: ...} (mirror left untouched on fetch failure).
    """
    if db_module is None:
        import db as db_module  # type: ignore[assignment]

    if "/" in repo:
        owner, repo_name = repo.split("/", 1)
    else:
        owner, repo_name = repo, repo

    mirror_open = {
        i["number"] for i in db_module.get_mirrored_issues(repo, state="open")
        if i.get("number") is not None
    }
    if not mirror_open:
        return {"reconciled": 0}

    try:
        gh_open = _fetch_open_issue_numbers(owner, repo_name)
    except Exception as exc:
        logger.warning("issues mirror reconcile fetch failed for %s: %s", repo, exc)
        return {"status": 0, "reconciled": 0, "error": str(exc)}

    stale = sorted(mirror_open - gh_open)
    n = db_module.mark_issues_closed(repo, stale) if stale else 0
    if n:
        logger.info(
            "issues mirror %s: reconciled %d stale-open row(s) to closed: %s",
            repo, n, stale,
        )
    return {"reconciled": n, "stale": stale}


BOOTSTRAP_RESTORE_NOTICE = (
    "history/order/settings start empty — restore from backup if migrating "
    "(backup restore / restore-db)"
)


def bootstrap_full_sync(repos: list[str], db_module=None) -> dict:
    """Run a one-time full GitHub sync on first run from an empty DB (issue #760).

    Detects an empty/absent mirror via the absent schema-marker row. If the marker
    is already present this is a no-op (skipped) and the caller proceeds straight
    to the ETag loop. Otherwise it syncs every repo synchronously, logs progress
    to stdout/server log, logs the local-authority restore notice, and — only when
    every repo synced without error — writes the schema-marker row so the next
    start skips the bootstrap. A failed repo leaves the marker unwritten so the
    bootstrap retries on the next start.

    Never raises: an empty or absent DB at startup must not crash the server.
    """
    if db_module is None:
        import db as db_module  # type: ignore[assignment]

    try:
        if db_module.is_bootstrap_complete():
            logger.info("[bootstrap] schema marker present — skipping full sync")
            return {"bootstrapped": False, "skipped": True, "synced": 0, "errors": 0}

        total = len(repos)
        msg = f"[bootstrap] empty DB detected — full GitHub sync starting for {total} repo(s)"
        logger.info(msg)
        print(msg, flush=True)

        synced = 0
        errors = 0
        for i, repo in enumerate(repos, 1):
            progress = f"[bootstrap] syncing {repo} ({i}/{total})"
            logger.info(progress)
            print(progress, flush=True)
            try:
                # Full paginated crawl, not the single-page ETag poll — the
                # mirror must hold the complete history (old sprint summaries
                # included) for mirror-backed reads to be trustworthy.
                result = full_sync_issues_mirror(repo, db_module=db_module)
            except Exception as exc:  # never let one repo abort the bootstrap
                logger.warning("[bootstrap] sync failed for %s: %s", repo, exc)
                errors += 1
                continue
            if (result.get("status", 0) in (0, None) or result.get("error")
                    or result.get("rate_limited")):
                # A rate-limited crawl is PARTIAL — leave the marker unwritten
                # so the bootstrap retries and completes on a later start.
                errors += 1
            else:
                synced += result.get("synced", 0)

        logger.info(BOOTSTRAP_RESTORE_NOTICE)
        print(BOOTSTRAP_RESTORE_NOTICE, flush=True)

        if errors == 0:
            db_module.mark_bootstrap_complete()
            done = f"[bootstrap] complete — {synced} issue(s) synced, schema marker written"
        else:
            done = (
                f"[bootstrap] {errors} repo(s) failed — schema marker NOT written; "
                "bootstrap will retry on next start"
            )
        logger.info(done)
        print(done, flush=True)
        return {
            "bootstrapped": errors == 0,
            "skipped": False,
            "synced": synced,
            "errors": errors,
        }
    except Exception as exc:  # defensive: bootstrap must never crash startup
        logger.warning("[bootstrap] unexpected error, continuing to ETag loop: %s", exc)
        return {"bootstrapped": False, "skipped": False, "synced": 0, "errors": 1}


def _sync_repo_issues_step(repo: str, db_module=None) -> bool:
    """Blocking issues-mirror step for one repo. Runs in a worker thread (#3111).

    Returns True when the mirror changed (HTTP 200) so the caller can
    invalidate the board on the event loop. Disk-I/O errors propagate
    (issue #2012) so the loop stops.
    """
    try:
        result = sync_issues_mirror(repo, db_module=db_module)
        if result.get("status") != 200:
            return False
        # #3070: a ticket given the label of an already signed-off
        # sprint goes straight to the backlog.
        try:
            from routers import signoff_service as _so  # noqa: PLC0415
            _so.reconcile_signed_off_labels(repo)
        except Exception as _exc:
            logger.debug("signed-off label reconcile skipped for %s: %s", repo, _exc)
        return True
    except Exception as exc:
        # Disk I/O error means DB corruption — run integrity_check, log
        # CRITICAL with restore hint, and abort the loop (issue #2012).
        _handle_disk_io(exc, db_module)  # no-op for non-disk-IO; raises for disk-IO
        logger.warning("issues mirror sync error for %s: %s", repo, exc)
        return False


def _sync_repo_followup_steps(repo: str, count: int, db_module=None) -> None:
    """Blocking milestones mirror + periodic reconcile for one repo (worker thread)."""
    # Milestones mirror (issue #877): kept fresh on the same sweep so the
    # GET milestones endpoint serves from the local DB at zero quota.
    try:
        import github_milestones
        github_milestones.sync_milestones_mirror(repo, db_module=db_module)
    except Exception as exc:
        _handle_disk_io(exc, db_module)  # abort on disk I/O (issue #2012)
        logger.warning("milestones mirror sync error for %s: %s", repo, exc)
    # Open-set reconcile (#756): periodic safety net that closes mirror
    # rows the incremental poll missed closing — runs every Nth sweep.
    if RECONCILE_EVERY_SWEEPS > 0 and count % RECONCILE_EVERY_SWEEPS == 0:
        try:
            reconcile_closed_issues(repo, db_module=db_module)
        except Exception as exc:
            _handle_disk_io(exc, db_module)  # abort on disk I/O (issue #2012)
            logger.warning("issues mirror reconcile error for %s: %s", repo, exc)


def _invalidate_board_on_loop(repo: str) -> None:
    """Broadcast board_invalidated. Must be called on the event loop (#3111)."""
    try:
        # Prefer the already-loaded standalone module (test path); fall
        # back to the routers package (production).
        try:
            from board_cache import invalidate_board as _inv  # noqa: PLC0415
        except ImportError:
            from routers.board_cache import invalidate_board as _inv  # type: ignore[no-redef]  # noqa: PLC0415,F811
        _inv(repo)
    except Exception as _exc:
        logger.warning("board invalidation failed for %s: %s", repo, _exc)


_sweep_lock: Optional[asyncio.Lock] = None


async def run_issues_sync_loop(
    repos: list[str],
    db_module=None,
    iterations: Optional[int] = None,
) -> None:
    """Periodic background loop that mirrors issues for each repo (issue #756).

    All blocking GitHub/DB work runs in worker threads (#3111) so the event
    loop keeps serving requests; board invalidation is done back on the loop.
    Only one sweep runs at a time and repos are processed in order.
    Sleeps get_sync_interval() seconds between sweeps. `iterations` bounds
    the loop for tests; None runs until cancelled.
    """
    global _sweep_lock
    if _sweep_lock is None:
        _sweep_lock = asyncio.Lock()
    count = 0
    while True:
        async with _sweep_lock:
            for repo in repos:
                changed = await asyncio.to_thread(_sync_repo_issues_step, repo, db_module)
                if changed:
                    _invalidate_board_on_loop(repo)
                await asyncio.to_thread(_sync_repo_followup_steps, repo, count, db_module)
        count += 1
        if iterations is not None and count >= iterations:
            return
        await asyncio.sleep(get_sync_interval())
