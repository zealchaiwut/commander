"""Complete-after-dispatch helper (issue #2357).

After a green API dispatch that opened a sprint→develop PR, merge that PR
(and optionally run the Finish close/UAT path) in one HTTP call.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Optional

from services.sprint_manager.dispatch_runner import list_dispatch_runs


def find_successful_sprint_pr(
    project_root: Path,
    sprint_label: str,
    repo: str,
    run_id: Optional[str] = None,
) -> Optional[dict]:
    """Return the newest done dispatch run that recorded a sprint_pr_number.

    With ``run_id`` only that run qualifies (#3048): an earlier run's open PR
    must never stand in for the current run's.
    """
    done = list_dispatch_runs(
        project_root,
        statuses={"done"},
        sprint_label=sprint_label,
        repo=repo,
    )
    # Prefer newest finished_at
    done.sort(key=lambda r: r.get("finished_at") or r.get("started_at") or "", reverse=True)
    if run_id is not None:
        done = [r for r in done if r.get("run_id") == run_id]
    for run in done:
        pr = run.get("sprint_pr_number")
        if pr:
            return {
                "run_id": run.get("run_id"),
                "sprint_pr_number": int(pr),
                "sprint_pr_url": f"https://github.com/{repo}/pull/{int(pr)}",
                "sprint_label": sprint_label,
                "tickets": list(run.get("tickets") or []),
            }
    return None


def build_complete_preview(
    *,
    project_root: Path,
    sprint_label: str,
    repo: str,
    uat_issues: list[dict] | None = None,
    run_id: Optional[str] = None,
) -> dict:
    """Dry-run payload: PR + UAT issue numbers that would be closed."""
    pr_info = find_successful_sprint_pr(project_root, sprint_label, repo, run_id=run_id)
    if pr_info is None:
        return {"ok": False, "reason": "no_sprint_pr", "sprint_pr": None, "uat_tickets": []}
    uat = uat_issues or []
    return {
        "ok": True,
        "reason": None,
        "sprint_pr": {
            "number": pr_info["sprint_pr_number"],
            "url": pr_info["sprint_pr_url"],
            "run_id": pr_info["run_id"],
        },
        "uat_tickets": [
            {"number": i.get("number"), "title": i.get("title", "")}
            for i in uat
        ],
        "tickets": pr_info.get("tickets") or [],
    }


def default_pr_state(pr_url: str, repo: str) -> dict:
    """Read PR state and CI rollup via ``gh``.

    Returns ``{"state": OPEN|MERGED|CLOSED, "ci": "passing"|"failing"|"pending"|"none"}``.
    Raises on gh failure so the caller refuses rather than merging blind.
    """
    import json
    import subprocess

    res = subprocess.run(
        ["gh", "pr", "view", pr_url, "--repo", repo, "--json", "state,statusCheckRollup"],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or res.stdout.strip() or "gh pr view failed")
    return summarize_pr_state(json.loads(res.stdout or "{}"))


def summarize_pr_state(data: dict) -> dict:
    """Collapse a ``gh pr view --json state,statusCheckRollup`` payload."""
    checks = data.get("statusCheckRollup") or []
    ci = "none"
    if checks:
        ci = "passing"
        for c in checks:
            status = (c.get("status") or "").upper()
            concl = (c.get("conclusion") or c.get("state") or "").upper()
            if status and status != "COMPLETED" and not c.get("state"):
                ci = "pending" if ci != "failing" else ci
            elif concl in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE"):
                ci = "failing"
            elif concl in ("PENDING", "EXPECTED", ""):
                ci = "pending" if ci != "failing" else ci
    return {"state": (data.get("state") or "").upper(), "ci": ci}


def gate_pr(pr_url: str, repo: str, pr_state_fn: Callable[[str, str], dict]) -> dict:
    """Idempotency + safety check before merging (#2415).

    An already-merged PR is a no-op success (``already_merged``); a closed PR
    or failing/pending CI is refused rather than handed to ``gh pr merge``.
    """
    out: dict = {"ok": True, "already_merged": False, "errors": []}
    try:
        state = pr_state_fn(pr_url, repo)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "already_merged": False,
                "errors": [f"could not read PR state: {exc}"]}
    out["pr_state"] = state
    status = (state.get("state") or "").upper()
    if status == "MERGED":
        out["already_merged"] = True
    elif status != "OPEN":
        out["ok"] = False
        out["errors"].append(f"sprint PR is {status or 'in an unknown state'}, not open")
    elif state.get("ci") in ("failing", "pending"):
        out["ok"] = False
        out["errors"].append(f"sprint PR CI is {state['ci']}; refusing to merge")
    return out


def complete_after_dispatch(
    *,
    project_root: Path,
    sprint_label: str,
    repo: str,
    preview: bool = False,
    uat_signoff: bool = False,
    finish_fn: Optional[Callable[..., Any]] = None,
    merge_pr_fn: Optional[Callable[[str, str], tuple[bool, str]]] = None,
    list_uat_fn: Optional[Callable[..., list[dict]]] = None,
    pr_state_fn: Optional[Callable[[str, str], dict]] = None,
    run_id: Optional[str] = None,
) -> dict:
    """Merge the dispatch-opened sprint PR; optionally Finish/UAT-close.

    ``preview=True`` never mutates. Without a successful sprint PR → caller
    should map ``ok: False`` / ``reason: no_sprint_pr`` to HTTP 409.
    """
    uat_issues: list[dict] = []
    if list_uat_fn is not None:
        try:
            uat_issues = list(list_uat_fn(repo_name=repo) or [])
        except Exception:
            uat_issues = []

    preview_payload = build_complete_preview(
        project_root=project_root,
        sprint_label=sprint_label,
        repo=repo,
        uat_issues=uat_issues,
        run_id=run_id,
    )
    if preview:
        return {"preview": True, **preview_payload}

    if not preview_payload["ok"]:
        return {"preview": False, **preview_payload}

    pr = preview_payload["sprint_pr"]
    result: dict = {
        "preview": False,
        "ok": True,
        "sprint_pr": pr,
        "merged": False,
        "uat_signoff": uat_signoff,
        "finish_result": None,
        "errors": [],
    }

    already_merged = False
    if pr_state_fn is not None:
        gate = gate_pr(pr["url"], repo, pr_state_fn)
        if "pr_state" in gate:
            result["pr_state"] = gate["pr_state"]
        if not gate["ok"]:
            result["ok"] = False
            result["errors"].extend(gate["errors"])
            return result
        already_merged = gate["already_merged"]
        if already_merged:
            result["already_merged"] = True

    if uat_signoff:
        if finish_fn is None:
            result["ok"] = False
            result["errors"].append("finish_fn not provided")
            return result
        finish_result = finish_fn(
            sprint_label=sprint_label,
            repo=repo,
            sprint_pr_url=pr["url"],
            merge_pr=not already_merged,
        )
        result["finish_result"] = finish_result
        result["merged"] = True
        return result

    # Merge-only path
    if already_merged:
        result["merged"] = True
        result["detail"] = "already merged"
        return result
    if merge_pr_fn is None:
        result["ok"] = False
        result["errors"].append("merge_pr_fn not provided")
        return result
    ok, detail = merge_pr_fn(pr["url"], repo)
    result["merged"] = ok
    if not ok:
        result["ok"] = False
        result["errors"].append(detail)
    else:
        result["detail"] = detail
    return result
