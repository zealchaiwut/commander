"""Sprint Executive Summary issue lifecycle for dispatch runs (#2958).

* ``ensure_summary_issue`` — at dispatch start: find-or-create the issue
  ``Sprint N Executive Summary`` (labels ``docs``, ``sprint-N``,
  ``sprint-summary``); idempotent across re-dispatch / overnight re-dispatch.
* ``update_summary_issue`` — when the run ends: rewrite the body with each
  ticket's outcome, sprint branch, sprint PR (or ``sprint_pr_error``) and the
  reviewer findings line.
* ``update_summary_for_finish`` — finish / complete-after-dispatch: refresh the
  same issue with the final shipped/merged state; never creates a second one.

Reuses ``summary.py`` (``create_summary_github_issue`` / ``generate_sprint_summary``).
Failures never abort the run; they are recorded (``summary_issue_error``) and logged.
"""
from __future__ import annotations

import logging
import re
from typing import Optional

from services.sprint_manager.summary_compat import _summary_sprint_display

log = logging.getLogger(__name__)


def summary_title(sprint_label: str) -> str:
    return f"Sprint {_summary_sprint_display(sprint_label, None)} Executive Summary"


def _github():
    import github_client  # noqa: PLC0415
    return github_client


def _sprint_number(sprint_label: str) -> Optional[int]:
    m = re.match(r"^sprint-(\d+)", sprint_label or "")
    return int(m.group(1)) if m else None


def _outcome_lines(run) -> list[str]:
    lines = ["| Ticket | Coder | Tester | Reason |", "|---|---|---|---|"]
    by_issue: dict[int, dict] = {}
    for o in run.outcomes:
        by_issue.setdefault(o.issue, {})[o.step] = o
    for t in run.tickets:
        steps = by_issue.get(t, {})
        cells, reason = [], ""
        for step in ("coder", "tester"):
            o = steps.get(step)
            if o is None:
                cells.append("not run")
            elif o.ok:
                cells.append("ok")
            else:
                cells.append("failed")
                reason = reason or (o.detail or "").strip().replace("\n", " ")[:200]
        if t in run.skipped:
            cells = ["skipped", "skipped"]
        elif t in run.dependency_skipped:
            reason = reason or "skipped: dependency failed or unknown"
        lines.append(f"| #{t} | {cells[0]} | {cells[1]} | {reason or '-'} |")
    return lines


def build_dispatch_section(run, *, final: bool) -> str:
    """Markdown block describing the run; deterministic and gh-free."""
    out = [f"## Dispatch run `{run.run_id}` — {run.status}", ""]
    out += _outcome_lines(run)
    out.append("")
    out.append(f"- Sprint branch: {run.sprint_branch or 'none'}")
    if run.sprint_pr_number:
        out.append(f"- Sprint PR: #{run.sprint_pr_number}")
    elif final:
        out.append(f"- Sprint PR: none (sprint_pr_error: {run.sprint_pr_error or 'not opened'})")
    rf = run.reviewer_findings
    if rf:
        out.append(
            f"- Reviewer: {rf.get('blockers', 0)} blockers, {rf.get('suggestions', 0)} "
            f"suggestions, {rf.get('nits', 0)} nits, {rf.get('follow_ups', 0)} follow-ups")
    fu = getattr(run, "reviewer_follow_ups", None) or []
    if fu:
        out.append("- Reviewer follow-up tickets: " + ", ".join(f"#{n}" for n in fu))
    if getattr(run, "reviewer_warning", None):
        out.append(f"- Reviewer warning: {run.reviewer_warning}")
    if run.error:
        out.append(f"- Run error: {run.error}")
    return "\n".join(out)


def _state_from_run(run, titles: dict):
    from services.sprint_manager.state import IssueState, SprintState  # noqa: PLC0415
    issues = []
    done = {o.issue for o in run.outcomes if o.step == "tester" and o.ok}
    for t in run.tickets:
        failed = next((o for o in run.outcomes if o.issue == t and not o.ok), None)
        if t in done:
            st, reason = "done", None
        elif t in run.skipped:
            st, reason = "skipped", "skipped by operator"
        elif failed is not None:
            st, reason = "skipped", (failed.detail or "failed")[:200]
        else:
            st, reason = "pending", None
        issues.append(IssueState(
            number=t, title=titles.get(str(t)) or f"#{t}", status=st, skip_reason=reason,
            failure_reason=reason if failed is not None else None,
            agent_status="completed" if st == "done" else ("failed" if failed else None)))
    return SprintState(sprint_label=run.sprint_label, sprint_number=_sprint_number(run.sprint_label),
                       project=run.repo or "", issues=issues, start_timestamp=run.started_at or "")


def build_body(run, *, final: bool) -> str:
    """Dispatch section plus the generated executive summary (best-effort)."""
    section = build_dispatch_section(run, final=final)
    try:
        from services.sprint_manager.dispatch_runner import _ticket_titles  # noqa: PLC0415
        from services.sprint_manager.summary import generate_sprint_summary  # noqa: PLC0415
        state = _state_from_run(run, _ticket_titles(run.repo, run.tickets))
        body = generate_sprint_summary(
            state, 0.0, end_reason=run.status if final else "in progress",
            repo_name=run.repo, sprint_branch=run.sprint_branch)
        return f"{section}\n\n---\n\n{body}"
    except Exception as exc:  # noqa: BLE001
        log.warning("generate_sprint_summary failed for %s: %s", run.sprint_label, exc)
        return section


def ensure_summary_issue(run, repo_root) -> None:
    """AC1/AC4: find or create the summary issue; record number/url or the error."""
    from services.sprint_manager.dispatch_runner import save_run  # noqa: PLC0415
    try:
        from services.sprint_manager.summary import create_summary_github_issue  # noqa: PLC0415
        num, url = create_summary_github_issue(
            content=build_body(run, final=False),
            sprint_number=_sprint_number(run.sprint_label),
            sprint_label=run.sprint_label, repo_name=run.repo)
        if not num:
            raise RuntimeError("gh could not create or find the summary issue")
        run.summary_issue_number, run.summary_issue_url = int(num), url
        run.summary_issue_error = None
    except Exception as exc:  # noqa: BLE001
        run.summary_issue_error = f"{type(exc).__name__}: {exc}"
        log.warning("summary issue create failed for %s: %s", run.sprint_label, exc)
    save_run(run, repo_root)


def update_summary_issue(run, repo_root) -> None:
    """AC2: rewrite the body when the run ends. Errors are recorded, never raised."""
    from services.sprint_manager.dispatch_runner import save_run  # noqa: PLC0415
    if not run.summary_issue_number:
        return
    try:
        _github().update_issue_body(
            run.summary_issue_number, build_body(run, final=True), repo_name=run.repo)
    except Exception as exc:  # noqa: BLE001
        run.summary_issue_error = f"update failed: {type(exc).__name__}: {exc}"
        log.warning("summary issue update failed for %s: %s", run.sprint_label, exc)
        save_run(run, repo_root)


def update_summary_for_finish(repo: str, sprint_label: str, note: str) -> dict:
    """AC3: append the final shipped/merged state to the existing issue.

    Never creates an issue. Returns ``{"summary_issue_number"?, "summary_error"?}``.
    """
    gh = _github()
    try:
        found = gh.search_issues_by_title(summary_title(sprint_label), repo_name=repo)
        if not found:
            return {"summary_error": f"no {summary_title(sprint_label)!r} issue to update"}
        num = found[0]["number"]
        body = (gh.get_issue(num, repo_name=repo).get("body") or "").split("\n\n## Final state")[0]
        gh.update_issue_body(num, f"{body}\n\n## Final state\n\n{note}", repo_name=repo)
        return {"summary_issue_number": num, "summary_issue_url": found[0].get("url")}
    except Exception as exc:  # noqa: BLE001
        log.warning("finish summary update failed for %s: %s", sprint_label, exc)
        return {"summary_error": f"{type(exc).__name__}: {exc}"}
