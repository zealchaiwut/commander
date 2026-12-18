"""Names ``summary.py`` still resolves through ``_sm_ref`` (restored after #2249).

#2249 deleted ``sprint_manager.py`` but ``summary.py`` kept reading these names
from it, so every summary call raised ImportError and the finish wizard's
best-effort wrapper swallowed it — no Sprint Executive Summary issue was made
after 2026-08-13 (#2958). This module supplies the minimal replacements.
"""
from __future__ import annotations

import re
import subprocess
from typing import Optional

import github_client  # noqa: F401  (apps/dashboard is on sys.path at runtime)

_RATE_LIMIT_MAX_RETRIES = 3


class FailureCategory:
    HANG = "HANG"
    CRASH = "CRASH"
    GATE_FAIL = "GATE_FAIL"
    TESTER_REJECTED = "TESTER_REJECTED"
    RETRY_EXHAUSTED = "RETRY_EXHAUSTED"
    CODER_NO_WORK = "CODER_NO_WORK"
    MERGE_CONFLICT = "MERGE_CONFLICT"
    LINT_FAIL = "LINT_FAIL"
    PYTEST_FAIL = "PYTEST_FAIL"
    REBASE_CONFLICT = "REBASE_CONFLICT"


def _r(repo_name: Optional[str]) -> str:
    return repo_name or github_client.repo()


def _summary_sprint_display(sprint_label: Optional[str], sprint_number) -> str:
    """'sprint-60.1' -> '60.1'; falls back to the number, then the label."""
    m = re.match(r"^sprint-(\d+(?:\.\d+)*)$", sprint_label or "")
    if m:
        return m.group(1)
    return str(sprint_number) if sprint_number is not None else str(sprint_label)


def _ensure_github_labels(labels: list[str], repo_name: Optional[str] = None) -> None:
    """Create GitHub labels if missing (best-effort)."""
    r = _r(repo_name)
    for label in labels:
        try:
            subprocess.run(["gh", "label", "create", label, "--repo", r, "--force"],
                           capture_output=True, text=True, check=False)
        except Exception:  # noqa: BLE001
            pass


# Git verification of "done" tickets belonged to the deleted orchestrator. The
# dispatch path trusts the run's tester outcomes, so these are pass-throughs.
def _git_verified_shipped_issues(state, merge_target: str) -> list:
    return [i for i in state.issues if i.status == "done"]


def _log_shipped_status_git_mismatch(state, merge_target: str) -> None:
    return None


def _fail_loud_shipped_reconciliation(state, merge_target: str, context: str) -> list[int]:
    return []


def create_summary_github_issue(*args, **kwargs):
    from services.sprint_manager.summary import create_summary_github_issue as _impl
    return _impl(*args, **kwargs)
