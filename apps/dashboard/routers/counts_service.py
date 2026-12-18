"""Single source for the counts shown on every surface (issue #2856).

History badge, History "All" chip, Overview Needs-attention count, sidebar
progress and Overview progress all read the fields built here; the UI never
recounts. Rule: done = done + UAT (CLAUDE.md), total = work tickets of the sprint.
"""
from __future__ import annotations

from collections import Counter


def sprint_progress(issues: list[dict], label: str | None) -> dict:
    """``{done, total}`` for *label*; UAT counts as done."""
    from routers.overview import _sprint_counts  # noqa: PLC0415 — avoid import cycle

    c = _sprint_counts(issues, label)
    return {"done": c["done"], "total": c["total"]}


def sprint_progress_for(repo: str | None, label: str | None) -> dict | None:
    """``{done, total}`` for *repo*/*label* from the local issues mirror (no GitHub).

    The one server-side source every surface (Plan row, Run header, sidebar pill,
    Overview) reads (#2925). ``None`` when the mirror is unavailable.
    """
    if not repo or not label:
        return None
    try:
        import db  # noqa: PLC0415
        rows = db.get_mirrored_issues(repo)
    except Exception:
        return None
    return sprint_progress(rows, label)


def newest_run_timestamp(runs: list[dict]) -> str | None:
    """Newest ``started_at`` across runs of any kind/status; ``None`` when none."""
    stamps = [r.get("started_at") for r in runs or [] if r and r.get("started_at")]
    return max(stamps) if stamps else None


def attention_counts(rows: list[dict] | None = None) -> dict:
    """``{total, by_repo}`` — number of Needs-attention rows, overall and per repo."""
    if rows is None:
        from routers.overview import collect_attention_rows  # noqa: PLC0415
        rows = collect_attention_rows()
    by_repo = Counter(r.get("repo") for r in rows)
    return {"total": len(rows), "by_repo": dict(by_repo)}


def needs_attention_count(project: str | None) -> int:
    """Rows in the Needs-attention list for *project* (``owner/repo``); all when None."""
    c = attention_counts()
    return c["by_repo"].get(project, 0) if project else c["total"]
