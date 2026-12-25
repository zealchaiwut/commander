"""GET /api/overview/attention — cross-project "Needs attention" list (issue #2494).

One row per item the operator should act on, across every project:

  failed          open ticket labelled ``needs-rework``            (Open log / Retry)
  ready_to_merge  sprint whose lifecycle is ``ready_to_merge``     (Finish)
  uat_waiting     sprint with open ``UAT`` tickets                 (Sign off)
  not_ready       draft sprint with a ticket missing acceptance
                  criteria                                          (Fix readiness)

A sprint appears in at most one row. Precedence (highest first):
ready_to_merge > uat_waiting > not_ready. Failed tickets are ticket rows, not
sprint rows, so they never compete with a sprint row. Rows are ordered by
category (failed, ready_to_merge, uat_waiting, not_ready), then project order,
then sprint/ticket. A project that cannot be read is skipped, not fatal.
Reads are mirror-backed (no GitHub calls beyond what the mirror does).
"""
from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import hashlib

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

_DASHBOARD_ROOT = Path(__file__).resolve().parent.parent
if str(_DASHBOARD_ROOT) not in sys.path:
    sys.path.insert(0, str(_DASHBOARD_ROOT))

import db  # noqa: E402
import github_client  # noqa: E402
import projects as projects_module  # noqa: E402
from sprint_label_re import SPRINT_BASE_LABEL_RE  # noqa: E402
from home_service import _project_identity  # noqa: E402
from services.sprint_manager.readiness import compute_readiness, size_letter  # noqa: E402
from project_resolver import resolve_project_path as _project_root_path  # noqa: E402

from routers import counts_service as _counts_service  # noqa: E402

router = APIRouter(tags=["overview"])

KIND_ORDER = ("failed", "ready_to_merge", "uat_waiting", "not_ready")
_SPRINT_RE = SPRINT_BASE_LABEL_RE
_AC_RE = re.compile(r"acceptance criteria", re.IGNORECASE)
_NON_WORK = {"sprint-summary", "docs", "documentation"}


def _labels(issue: dict) -> set[str]:
    return {lbl.get("name", "") for lbl in issue.get("labels", [])}


def _sprint_of(issue: dict) -> str | None:
    return next((n for n in sorted(_labels(issue)) if _SPRINT_RE.match(n)), None)


def _base(slug: str) -> str:
    return f"/project/{quote(slug, safe='')}/sprint-mgmt"


# UX-A6 (#2839): the mock's four public types, one per internal kind.
TYPE_OF_KIND = {"failed": "failed", "ready_to_merge": "merge",
                "uat_waiting": "uat", "not_ready": "not_ready"}
PARKED_REASON = "Parked by autopilot"


def _row(kind: str, repo: str, slug: str, name: str, sprint: str | None,
         ticket: int | None, title: str, href: str, actions: list[dict],
         reason: str = "", created_at: str | None = None) -> dict:
    ident = f"{kind}:{repo}:{ticket if ticket is not None else sprint}"
    return {"id": ident, "kind": kind, "type": TYPE_OF_KIND[kind], "project": name,
            "slug": slug, "repo": repo, "sprint": sprint, "ticket": ticket,
            "title": title, "reason": reason, "created_at": created_at,
            "href": href, "actions": actions}


def _issue_ts(issue: dict) -> str | None:
    return issue.get("updatedAt") or issue.get("updated_at") or issue.get("createdAt") or None


def _oldest_ts(issues: list[dict]) -> str | None:
    ts = [t for t in (_issue_ts(i) for i in issues) if t]
    return min(ts) if ts else None


def _open_issues(repo: str) -> list[dict]:
    """Open issues, mirror-backed. Falls back to the body-less mirror rows so a
    mirror without bodies still surfaces failed/merge/uat rows."""
    issues = github_client.cached_open_issues_with_body(repo)
    if issues is None:
        issues = db.get_mirrored_issues(repo, "open")
    return [i for i in issues if i.get("state", "open") == "open"]


def _ticket_signature(issues: list[dict]) -> str:
    """Fingerprint of a sprint's tickets: changes when one is added, removed,
    edited (updatedAt/title/body) or re-estimated (size label) (#3106)."""
    parts = sorted(
        f"{i.get('number')}|{_issue_ts(i) or ''}|{i.get('title', '')}|"
        f"{hashlib.sha1((i.get('body') or '').encode()).hexdigest()[:10]}|"
        f"{','.join(sorted(n for n in _labels(i) if size_letter(n)))}"
        for i in issues)
    return hashlib.sha1("\n".join(parts).encode()).hexdigest()


def _sprint_sort_key(label: str) -> tuple:
    """Numeric sort key tolerant of dotted labels (sprint-1024.1)."""
    try:
        return tuple(int(p) for p in label.split("-", 1)[1].split("."))
    except (IndexError, ValueError):
        return (10**9, label)


def _child_finished(parent: str, rows_by_label: dict, merged: set, issues: list[dict]) -> bool:
    """True when *parent* has a child sprint (``parent.k``) that finished, i.e. its
    failed tickets were retried and the retry completed (#2904)."""
    prefix = parent + "."
    for lbl, row in rows_by_label.items():
        if lbl.startswith(prefix) and (
                db.canonical_lifecycle(row.get("state")) == "completed"
                or f"sprint/{lbl}" in merged):
            return True
    return False


def _project_rows(proj: dict) -> list[dict]:
    repo = proj["repo"]
    slug = repo.split("/")[-1]
    ident = _project_identity(repo, proj, slug)
    name = ident["name"]
    base = _base(slug)
    issues = _open_issues(repo)
    lifecycle = {}
    created: dict[str, str] = {}
    for r in db.list_sprints_lifecycle():
        if r.get("project") == repo and r.get("label"):
            lifecycle[r["label"]] = db.canonical_lifecycle(r.get("state"))
            if r.get("created_at"):
                created[r["label"]] = r["created_at"]

    rows: list[dict] = []
    taken: set[str] = set()

    for i in sorted(issues, key=lambda x: x.get("number", 0)):
        if "needs-rework" not in _labels(i):
            continue
        n = i["number"]
        sprint = _sprint_of(i)
        log = f"{base}?view=history&filter=failed&ticket={n}"
        rows.append(_row("failed", repo, slug, name, sprint, n, i.get("title", ""), log, [
            {"type": "open_log", "label": "Open log", "href": log},
            {"type": "retry", "label": "Retry", "method": "POST",
             "url": f"/api/sprints/{quote(sprint or '', safe='')}/retry-child",
             "body": {"project": repo, "tickets": [n]}},
        ], reason="Failed and needs rework", created_at=_issue_ts(i)))

    by_sprint: dict[str, list[dict]] = {}
    for i in issues:
        s = _sprint_of(i)
        if s and not (_labels(i) & _NON_WORK):
            by_sprint.setdefault(s, []).append(i)

    def sprint_row(kind: str, s: str, action_type: str, label: str, href: str,
                   reason: str = "", secondary: dict | None = None,
                   readiness: dict | None = None):
        taken.add(s)
        acts = ([secondary] if secondary else []) + [
            {"type": action_type, "label": label, "href": href}]
        row = _row(kind, repo, slug, name, s, None, s, href, acts, reason=reason,
                   created_at=created.get(s) or _oldest_ts(by_sprint.get(s, [])))
        if readiness is not None:
            row["readiness"] = readiness
        rows.append(row)

    # Failed sprint (lifecycle failed / needs_rework) with no failed-ticket row.
    ticket_failed = {r["sprint"] for r in rows if r["kind"] == "failed"}
    for s, st in sorted(lifecycle.items()):
        if st in ("failed", "needs_rework") and s not in ticket_failed and _SPRINT_RE.match(s):
            log = f"{base}?view=history&filter=failed&sprint={s}"
            rows.append(_row("failed", repo, slug, name, s, None, s, log, [
                {"type": "open_log", "label": "Open log", "href": log},
                {"type": "retry", "label": "Retry", "href": log},
            ], reason="Sprint failed", created_at=created.get(s)))

    sprints = [s for s in set(lifecycle) | set(by_sprint) if _SPRINT_RE.match(s)]
    sprints.sort(key=_sprint_sort_key)
    # Completed / hidden sprints are never actionable; the resolver decides (#2853).
    from services.sprint_manager import sprint_state as _resolver  # noqa: PLC0415
    from services.sprint_manager import sprint_view as _sprint_view  # noqa: PLC0415
    try:
        live = _resolver.running_sprints(repo)
        merged = github_client.peek_merged_sprint_branches(repo)
    except Exception:
        live, merged = [], set()
    rows_by_label = {r["label"]: r for r in db.list_sprints_lifecycle()
                     if r.get("project") == repo and r.get("label")}
    inactive = {
        s for s in sprints
        if _sprint_view.build_sprint_view(
            s, repo, issues=issues, live=live, runs=[],
            lifecycle=(rows_by_label.get(s) or {}).get("state"),
            merged_branches=merged, row=rows_by_label.get(s))["state"]
        in ("completed", "hidden")
    }
    # Sprint-level rows (no ticket) need open GitHub tickets; 0 open => nothing to act on.
    # ready_to_merge is exempt: its tickets may already be closed while the PR is open.
    inactive |= {s for s in sprints if s not in by_sprint and lifecycle.get(s) != "ready_to_merge"}
    # Failed tickets retried into a child sprint that finished are resolved (#2904).
    inactive |= {s for s in sprints if _child_finished(s, rows_by_label, merged, issues)}
    running_now = {s for s in sprints if _sprint_view.build_sprint_view(
        s, repo, issues=issues, live=live, runs=[],
        lifecycle=(rows_by_label.get(s) or {}).get("state"),
        merged_branches=merged, row=rows_by_label.get(s))["state"] == "running"}
    sprints = [s for s in sprints if s not in inactive]
    rows[:] = [r for r in rows if r["sprint"] not in inactive]
    for s in sprints:
        if lifecycle.get(s) == "ready_to_merge" and github_client.sprint_ready_to_merge(s, repo):
            sprint_row("ready_to_merge", s, "finish", "Finish",
                       f"{base}?view=board&sprint={s}&action=finish",
                       reason="Sprint PR ready to merge")
    for s in sprints:
        n_uat = _resolver.uat_waiting_count(s, by_sprint.get(s, []))  # shared with Plan (#3056)
        # A running sprint is not waiting for sign-off yet (#3087).
        if s not in taken and s not in running_now and lifecycle.get(s) != "deleted" and n_uat:
            sprint_row("uat_waiting", s, "sign_off", "Sign off",
                       f"{base}?view=history&sprint={s}&action=signoff",
                       reason=f"{n_uat} ticket{'s' if n_uat != 1 else ''} waiting for sign-off",
                       secondary={"type": "open_uat", "label": "Open UAT",
                                  "href": f"{base}?view=history&sprint={s}"})
    for s in sprints:
        if s in taken or s in running_now or lifecycle.get(s) not in (None, "draft", "unknown"):
            continue
        tickets = [{"number": i["number"],
                    "has_ac": not ("body" in i and not _AC_RE.search(i.get("body") or "")),
                    "size": next((n for n in _labels(i) if size_letter(n)), None)}
                   for i in by_sprint.get(s, [])]
        if not tickets:
            continue
        # Overview sees only GitHub labels, not estimate files, so it cannot judge
        # "unestimated"; AC + budget use the same code as the Plan checklist.
        rd = compute_readiness(tickets, check_unestimated=False)
        if not rd["ready"]:
            sprint_row("not_ready", s, "fix_readiness", "Fix readiness",
                       f"{base}?view=preflight-fix&sprint={s}",
                       reason="Not ready: " + ", ".join(rd["failing"]),
                       readiness=rd)
            rows[-1]["signature"] = _ticket_signature(by_sprint.get(s, []))
            rows[-1]["actions"].append({"type": "skip", "label": "Skip", "method": "POST",
                                        "url": "/api/overview/skip",
                                        "body": {"project": repo, "sprint": s}})
    for r in rows:  # the project's one colour for the tag (#3108)
        r["color"] = ident["color"]
    return rows


def drop_running_not_ready(rows: list[dict], running: set[tuple[str, str]]) -> list[dict]:
    """Drop ``not_ready`` rows whose sprint is running (#2993). The one rule shared
    by the Overview list/badge, the sidebar badge and sprint history."""
    return [r for r in rows
            if not (r["kind"] == "not_ready" and (r.get("repo"), r.get("sprint")) in running)]


def _running_pairs() -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    try:
        from services.sprint_manager import sprint_state  # noqa: PLC0415
        for proj in projects_module.load_projects():
            out |= {(proj["repo"], r.get("sprint_label"))
                    for r in sprint_state.running_sprints(proj["repo"])}
    except Exception:
        pass
    return out


def collect_attention_rows() -> list[dict]:
    """Visible attention rows (skipped sprints removed). Single source for the
    Overview list, the sidebar badge and the phone Now page (#2839, #3106)."""
    return partition_attention_rows()[0]


def partition_attention_rows() -> tuple[list[dict], list[dict]]:
    """``(visible, skipped)``. A skip lapses when the sprint's ticket signature changed."""
    rows = _all_attention_rows()
    marks = db.list_skipped_sprints()
    if not marks:
        return rows, []
    visible, skipped = [], []
    for r in rows:
        key = (r.get("repo"), r.get("sprint"))
        if r["kind"] == "not_ready" and key in marks:
            if marks[key] == r.get("signature"):
                skipped.append(r)
                continue
            try:
                db.delete_skipped_sprint(*key)  # tickets changed: it is back
            except Exception:
                pass
        visible.append(r)
    return visible, skipped


def _all_attention_rows() -> list[dict]:
    per_project: list[list[dict]] = []
    for proj in projects_module.load_projects():
        try:
            per_project.append(_project_rows(proj))
        except Exception:  # unknown / deleted / unreadable project
            continue
    rows = [r for kind in KIND_ORDER for rs in per_project for r in rs if r["kind"] == kind]
    rows = _mark_parked(rows)
    return drop_running_not_ready(rows, _running_pairs())


def _mark_parked(rows: list[dict]) -> list[dict]:
    """Tickets the latest autopilot run parked surface as ``parked`` rows (#3030).

    A parked ticket that already has a failed row is relabelled in place (no
    duplicate); one without is added after the failed rows. Never raises."""
    try:
        from services.sprint_manager.autopilot_view import parked_tickets  # noqa: PLC0415
        from .sprints import _commander_repo_root  # noqa: PLC0415
        parked = parked_tickets(_commander_repo_root())
    except Exception:
        return rows
    by_key = {(r["repo"], r["ticket"]): r for r in rows if r["kind"] == "failed"}
    names = {p["repo"]: p for p in projects_module.load_projects()}
    extra: list[dict] = []
    for p in parked:
        href = f"/autopilot/{quote(p['autopilot_id'], safe='')}"
        existing = by_key.get((p["repo"], p["ticket"]))
        if existing:
            existing.update(type="parked", reason=PARKED_REASON, href=href)
            continue
        slug = p["repo"].split("/")[-1]
        proj = names.get(p["repo"])
        name = _project_identity(p["repo"], proj, slug)["name"] if proj else slug
        row = _row("failed", p["repo"], slug, name, p["sprint"], p["ticket"],
                   p["detail"], href, [{"type": "open_night", "label": "Open night", "href": href}],
                   reason=PARKED_REASON)
        row["type"] = "parked"
        extra.append(row)
    idx = max((i for i, r in enumerate(rows) if r["kind"] == "failed"), default=-1) + 1
    return rows[:idx] + extra + rows[idx:]


def _last_run_stats(repo: str) -> dict:
    """Newest finished dispatch run for *repo*: status, finished_at, passed/failed (#2862)."""
    try:
        from services.sprint_manager.dispatch_runner import list_dispatch_runs  # noqa: PLC0415
        from pathlib import Path as _P  # noqa: PLC0415
        runs = list_dispatch_runs(_P(_project_root_path(repo)), statuses=None, repo=repo)
    except Exception:
        return {}
    runs = [r for r in runs if r.get("finished_at")]
    if not runs:
        return {}
    r = max(runs, key=lambda x: x.get("finished_at") or "")
    outs = r.get("outcomes") or []
    return {"run_status": r.get("status"), "finished_at": r.get("finished_at"),
            "passed": sum(1 for o in outs if o.get("ok") and o.get("step") == "tester"),
            "failed": sum(1 for o in outs if not o.get("ok"))}


@router.get("/api/overview/attention")
def get_overview_attention():
    """Served from the background-refreshed snapshot (#3075)."""
    import snapshot_cache  # noqa: PLC0415
    return snapshot_cache.serve(("overview-attention",), _build_overview_attention)


class SkipBody(BaseModel):
    project: str
    sprint: str


@router.post("/api/overview/skip")
def skip_sprint(body: SkipBody):
    """Hide a Not ready sprint's reminder until its tickets change (#3106). Plan is untouched."""
    _, skipped = partition_attention_rows()
    if any(r["repo"] == body.project and r["sprint"] == body.sprint for r in skipped):
        return {"ok": True, "skipped": True}
    row = next((r for r in collect_attention_rows() if r["kind"] == "not_ready"
                and r["repo"] == body.project and r["sprint"] == body.sprint), None)
    if row is None:
        raise HTTPException(404, "Only Not ready sprints can be skipped")
    db.set_skipped_sprint(body.project, body.sprint, row["signature"])
    _invalidate_snapshots()
    return {"ok": True, "skipped": True}


@router.post("/api/overview/unskip")
def unskip_sprint(body: SkipBody):
    db.delete_skipped_sprint(body.project, body.sprint)
    _invalidate_snapshots()
    return {"ok": True, "skipped": False}


def _invalidate_snapshots() -> None:
    try:
        import snapshot_cache  # noqa: PLC0415
        snapshot_cache.clear()
    except Exception:
        pass


def _build_overview_attention():
    rows, skipped_rows = partition_attention_rows()
    projs = projects_module.load_projects()
    try:
        import server as srv  # noqa: PLC0415
        running = len(srv._merge_dispatch_running(srv._all_sprints_running()))
    except Exception:
        srv, running = None, 0
    last_results: list[dict] = []
    if not rows:
        from home_service import home_project_data  # noqa: PLC0415
        for proj in projs:
            try:
                h = home_project_data(proj, [], getattr(srv, "_sprint_statuses", {}))
                ls = h.get("last_sprint") or {}
                last_results.append({"project": h.get("name") or proj["repo"],
                                     "sprint": ls.get("sprint_num"), "status": ls.get("status"),
                                     **_last_run_stats(proj["repo"])})
            except Exception:
                continue
    by_repo = _counts_service.attention_counts(rows)["by_repo"]
    running_sprints: list[dict] = []
    try:
        from services.sprint_manager import sprint_state  # noqa: PLC0415
        for proj in projs:
            running_sprints += [{"repo": proj["repo"], "sprint": r.get("sprint_label")}
                                for r in sprint_state.running_sprints(proj["repo"])]
    except Exception:
        pass
    return {"count": len(rows), "running_sprints": running_sprints, "needs_attention_count": len(rows),
            "needs_attention_by_repo": by_repo, "rows": rows,
            "skipped": [{"repo": r["repo"], "project": r["project"], "sprint": r["sprint"]}
                        for r in skipped_rows], "last_results": last_results,
            "summary": {"projects": len(projs), "running": running, "attention": len(rows)}}


# ── GET /api/overview/projects — dense projects table (issue #2495) ──────────

def _sprint_counts(issues: list[dict], sprint: str | None) -> dict:
    """done/failed/running/total for *sprint*; UAT counts as done (CLAUDE.md)."""
    out = {"done": 0, "failed": 0, "running": 0, "total": 0}
    if not sprint:
        return out
    for i in issues:
        if sprint not in _labels(i) or (_labels(i) & _NON_WORK):
            continue
        col = github_client.classify_issue(i)
        out["total"] += 1
        if col in ("done", "uat"):
            out["done"] += 1
        elif "needs-rework" in _labels(i):
            out["failed"] += 1
        elif col in ("in-progress", "sit"):
            out["running"] += 1
    return out


def _latest_run(repo: str) -> dict | None:
    from services.sprint_manager.dispatch_runner import list_dispatch_runs  # noqa: PLC0415
    runs = list_dispatch_runs(
        Path(__file__).resolve().parent.parent.parent.parent, statuses=None, repo=repo)
    runs = [r for r in runs if r.get("started_at")]
    return max(runs, key=lambda r: r["started_at"]) if runs else None


def newest_run_started_at(repo: str) -> str | None:
    """Newest start time across runs of any kind (dispatch/overnight/queue) and status (#2925)."""
    try:
        from services.sprint_manager.dispatch_runner import list_sprint_runs  # noqa: PLC0415
        runs = list_sprint_runs(
            Path(__file__).resolve().parent.parent.parent.parent, None, repo=repo)
    except Exception:
        return None
    return _counts_service.newest_run_timestamp(runs)


def _quality(srv, repo: str) -> tuple[float | None, float | None]:
    """(1st-pass %, rework %) from the existing analytics metrics definition."""
    try:
        m = srv._compute_analytics_metrics(_project_root_path(repo))
    except Exception:
        return None, None
    if not (m.get("first_pass_rate") or {}).get("total_completed"):
        return None, None
    return (round(m["first_pass_rate"]["rate"] * 100, 1),
            round(m["rework_rate"]["rate"] * 100, 1))


def _uat_sprint(issues: list[dict]) -> str | None:
    """Highest sprint label that has a UAT-labelled open ticket (awaiting sign-off)."""
    best: tuple[int, str] | None = None
    for i in issues:
        if i.get("state", "open") != "open" or "UAT" not in _labels(i):
            continue
        for lbl in _labels(i):
            m = re.match(r"^sprint-(\d+)$", lbl or "")
            if m and (best is None or int(m.group(1)) > best[0]):
                best = (int(m.group(1)), lbl)
    return best[1] if best else None


def _run_duration(run: dict | None) -> int | None:
    if not run or not run.get("started_at") or not run.get("finished_at"):
        return None
    try:
        a = datetime.fromisoformat(str(run["started_at"]).replace("Z", "+00:00"))
        b = datetime.fromisoformat(str(run["finished_at"]).replace("Z", "+00:00"))
        return max(0, int((b - a).total_seconds()))
    except (ValueError, TypeError):
        return None


def _last_sprint_summary(issues: list[dict], run: dict | None) -> dict | None:
    """Last finished dispatch run: {label, status ('done'|'failed'), counts}."""
    if not run or run.get("status") in ("queued", "running") or not run.get("sprint_label"):
        return None
    label = run["sprint_label"]
    counts = _sprint_counts(issues, label)
    failed = run.get("status") not in ("completed", "done", "succeeded", "success") or counts["failed"] > 0
    return {"label": label, "status": "failed" if failed else "done", "counts": counts}


def _table_row(srv, proj: dict, running: list[dict]) -> dict:
    from home_service import home_project_data  # noqa: PLC0415
    repo = proj["repo"]
    home = home_project_data(proj, running, srv._sprint_statuses)
    run = _latest_run(repo)
    live = next((r for r in running if r.get("project") == repo), None)
    sprint = (live or {}).get("sprint_label") or (run or {}).get("sprint_label")
    if not sprint:
        sprint = next(iter(sorted((proj.get("active_sprints") or {}), key=int, reverse=True)), None)
        sprint = f"sprint-{sprint}" if sprint else None
    try:
        issues = db.get_mirrored_issues(repo)
    except Exception:
        issues = []
    active = bool(run and run.get("status") in ("queued", "running"))
    uat_sprint = _uat_sprint(issues) if home.get("status") == "uat-pending" else None
    last_done = _last_sprint_summary(issues, run)
    last_sprint = home.get("last_sprint") or {}
    first_pass, rework = _quality(srv, repo)
    view_running = False
    if sprint:
        try:  # running status from the shared sprint view (#2991)
            from services.sprint_manager import sprint_view  # noqa: PLC0415
            view_running = sprint_view.build_sprint_view(
                sprint, repo, issues=issues, live=running, runs=[])["running"]
        except Exception:
            view_running = bool(live)
    return {
        "sprint_running": view_running,
        # Only a run in flight has a provider; idle and legacy runs show none (#3107).
        "provider": (run or {}).get("provider") if active else None,
        "repo": repo, "slug": repo.split("/")[-1], "name": home.get("name"),
        "color": home.get("color"), "status": home.get("status"),
        "uat_sprint": uat_sprint, "last_sprint": last_done,
        "last_run_duration_sec": _run_duration(run),
        "sprint": sprint, "counts": _sprint_counts(issues, sprint),
        "progress": _counts_service.sprint_progress(issues, sprint),  # same source as sidebar/run (#2925)
        "now_on": ({"issue": run.get("current_issue"), "step": run.get("current_step")}
                   if active and run.get("current_step") else None),
        "started_by": (run or {}).get("started_by") or ("unknown" if run else None),
        "last_run": newest_run_started_at(repo) or (run or {}).get("started_at")
                    or last_sprint.get("date"),
        "backlog": home.get("backlog_count", 0),
        "first_pass_rate": first_pass, "rework_rate": rework,
        "href": f"/project/{quote(repo.split('/')[-1], safe='')}/sprint-mgmt",
    }


@router.get("/api/overview/projects")
def get_overview_projects():
    import server as srv  # noqa: PLC0415 — deferred, avoids circular import
    running = srv._merge_dispatch_running(srv._all_sprints_running())
    rows = []
    for proj in projects_module.load_projects():
        try:
            rows.append(_table_row(srv, proj, running))
        except Exception:  # an unreadable project must not hide the others
            continue
    return {"count": len(rows), "projects": rows}
