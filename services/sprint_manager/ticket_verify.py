"""Verify a ticket actually advanced after a dispatch step (issue #2328).

#2324 fixed "the agent failed and exited 0". This module covers the cases where
the agent ran *successfully* and the ticket still did not move. All three were
observed in real runs on viral-radar sprint-7:

  1. **The lifecycle was skipped.** #80's tester passed; PR #85 stayed open and
     the label stayed `backlog`. Dispatch moved on believing it was finished.

  2. **Contradictory labels.** #82 ended up carrying `needs-rework` *and* `UAT`
     at once — its tester set the former mid-run and never cleared it. That is
     not cosmetic: `POST /rerun` resets every ticket carrying `needs-rework`, so
     a rerun would have reset merged, verified work back to `backlog`.

  3. **A negative verdict in a successful run.** #83's tester completed, wrote a
     full report, and explicitly *recommended `needs-rework` and declined to
     merge*. Dispatch recorded `ok=True`. The verdict was in the report; nothing
     read it.

The judgments below are pure functions so they can be tested without GitHub.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Optional

REWORK_LABEL = "needs-rework"
TERMINAL_LABELS = ("UAT", "UAT-approved", "done")
POST_CODER_LABELS = ("SIT", "UAT", "UAT-approved", "done")

# Phrases an agent uses when it completed but is telling you NOT to proceed.
# Deliberately narrow: a false positive stops a good run, so each pattern must
# express a recommendation, not merely mention the words.
_REWORK_PATTERNS = (
    r"recommend(?:ed|ing)?\s+\*{0,2}needs-rework",
    r"recommend(?:ed|ing)?\s+(?:a\s+)?rework",
    r"should\s+not\s+be\s+merged",
    r"blocking\s+(?:the\s+)?merge",
)

# Merge-refusal phrases. Only meaningful from the tester, whose job is to merge.
# A coder is told never to merge, so "I did not merge it" from a coder is the
# workflow being followed, not a verdict — matching it stopped good runs on
# viral-radar sprint-17 (#198, #205) and lookout.
_TESTER_ONLY_REWORK_PATTERNS = (
    r"not\s+merging\s+as[- ]is",
    r"did\s+not\s+merge",
    r"declin(?:e|ed|ing)\s+to\s+merge",
)


def report_recommends_rework(text: str, step: str = "tester") -> tuple[bool, str]:
    """True when an agent's own report says the work should not be merged.

    The agent is the one that read the acceptance criteria. When it says the
    ticket is not done, that outranks the fact that its process exited cleanly.
    Merge-refusal phrases are only read from the tester step; see
    ``_TESTER_ONLY_REWORK_PATTERNS``.
    """
    if not text:
        return False, ""
    lowered = text.lower()
    patterns = _REWORK_PATTERNS
    if step != "coder":
        patterns = _REWORK_PATTERNS + _TESTER_ONLY_REWORK_PATTERNS
    for pattern in patterns:
        m = re.search(pattern, lowered)
        if m:
            excerpt = text[max(0, m.start() - 90): m.end() + 90].strip().replace("\n", " ")
            return True, f"agent recommended rework: …{excerpt}…"
    return False, ""


def labels_are_contradictory(labels: list[str]) -> tuple[bool, str]:
    """True when a ticket holds `needs-rework` alongside a terminal label.

    A ticket in both states is in no valid state, and leaving it there arms the
    rerun endpoint to undo finished work.
    """
    names = set(labels or [])
    if REWORK_LABEL not in names:
        return False, ""
    clash = names.intersection(TERMINAL_LABELS)
    if clash:
        return True, (
            f"ticket carries {REWORK_LABEL} and {'/'.join(sorted(clash))} at once — "
            "a rerun would reset finished work"
        )
    return False, ""


def ticket_advanced(labels: list[str], step: str) -> tuple[bool, str]:
    """Whether the ticket's labels moved as the step should have moved them."""
    names = set(labels or [])

    if REWORK_LABEL in names:
        return False, f"ticket is labelled {REWORK_LABEL}"

    if step == "coder":
        if names.intersection(POST_CODER_LABELS):
            return True, ""
        return False, (
            "coder finished but the ticket is still not at SIT "
            f"(labels: {', '.join(sorted(names)) or 'none'})"
        )

    if step == "tester":
        if names.intersection(TERMINAL_LABELS):
            return True, ""
        return False, (
            "tester passed but the ticket never reached UAT "
            f"(labels: {', '.join(sorted(names)) or 'none'})"
        )

    return True, ""


def verify_step(
    *,
    step: str,
    issue: int,
    repo: Optional[str],
    report: str,
    fetch_labels: Callable[[int, Optional[str]], list[str]],
    fetch_open_pr: Optional[Callable[[int, Optional[str]], Any]] = None,
    apply_label: Optional[Callable[[int, str, Optional[str]], None]] = None,
) -> tuple[bool, str]:
    """Return (ok, reason) for a step whose agent reported success.

    Checks are ordered cheapest-and-most-decisive first: the agent's own verdict,
    then label sanity, then whether the ticket moved, then whether a PR is still
    open behind a passing tester.
    """
    rework, why = report_recommends_rework(report, step=step)
    if rework:
        return False, why

    try:
        labels = fetch_labels(issue, repo)
    except Exception as exc:
        # Cannot verify is not the same as verified. Refuse rather than assume.
        return False, f"could not read labels for #{issue}: {exc}"

    clash, why = labels_are_contradictory(labels)
    if clash:
        return False, why

    advanced, why = ticket_advanced(labels, step)
    if not advanced and apply_label is not None and step in ("coder", "tester"):
        # The agent reported success but could not write the label (#2913).
        # Commander applies it; a tester with an unmerged PR is not a success.
        blocked = False
        if step == "tester" and fetch_open_pr is not None:
            try:
                blocked = bool(fetch_open_pr(issue, repo))
            except Exception:
                blocked = False
        if not blocked:
            try:
                apply_label(issue, step, repo)
                labels = fetch_labels(issue, repo)
                advanced, why = ticket_advanced(labels, step)
            except Exception as exc:
                return False, f"{why}; Commander could not apply the label: {exc}"
    if not advanced:
        return False, why

    if step == "tester" and fetch_open_pr is not None:
        try:
            open_pr = fetch_open_pr(issue, repo)
        except Exception:
            open_pr = None
        if open_pr:
            return False, (
                f"tester passed but PR #{open_pr} is still open — nothing merged"
            )

    return True, ""


# ---------------------------------------------------------------------------
# Merge-on-branch verification (issue #2963)
#
# A UAT label is only a claim. sprint-1049 ended with three UAT tickets whose
# merges finish_feature.py had refused, so none of their code was on the sprint
# branch. These helpers check git itself.
# ---------------------------------------------------------------------------
import subprocess as _subprocess

UNMERGED_DETAIL = "tester reported pass but merge not on sprint branch"


def _git(args: list[str], cwd, run=None) -> tuple[int, str]:
    run = run or _subprocess.run
    try:
        out = run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=120)
    except Exception as exc:  # noqa: BLE001
        return 1, str(exc)
    return out.returncode, out.stdout or ""


def issue_merged_on_branch(issue: int, branch: str, cwd, run=None) -> Optional[bool]:
    """True/False whether ``issue``'s code is on ``origin/<branch>``; None if unknown.

    Merged means: a merge commit on the branch names ``#<issue>``, or the
    feature branch head is an ancestor of the branch. ``None`` (git could not
    answer, e.g. no fetch access) lets callers fail open rather than demote
    good tickets on an infrastructure error.
    """
    rc, _ = _git(["fetch", "origin", branch], cwd, run)
    if rc != 0:
        return None
    rc, out = _git(["log", f"origin/{branch}", "--merges", "--format=%s%n%b"], cwd, run)
    if rc != 0:
        return None
    if re.search(rf"#{issue}(?!\d)", out):
        return True
    rc, refs = _git(["branch", "-r", "--list", f"origin/feature/{issue}-*"], cwd, run)
    if rc == 0:
        for ref in refs.split():
            rc, _ = _git(["merge-base", "--is-ancestor", ref, f"origin/{branch}"], cwd, run)
            if rc == 0:
                return True
    return False


def issue_merged_on_any(issue: int, branches: list[str], cwd, run=None) -> Optional[bool]:
    """Merged on any of ``branches``; None only when no branch said True and one was unknown."""
    results = [issue_merged_on_branch(issue, b, cwd, run) for b in branches]
    if any(r is True for r in results):
        return True
    if any(r is None for r in results):
        return None
    return False


def failed_ticket_commits(
    branch: str, since: str, failed: list[int], cwd, run=None
) -> list[int]:
    """Tickets in ``failed`` referenced by commits on ``origin/<branch>`` since ``since``."""
    if not failed:
        return []
    rc, _ = _git(["fetch", "origin", branch], cwd, run)
    if rc != 0:
        return []
    args = ["log", f"origin/{branch}", "--format=%B%x00"]
    if since:
        args.insert(2, f"--since={since}")
    rc, out = _git(args, cwd, run)
    if rc != 0:
        return []
    return sorted(n for n in set(failed) if re.search(rf"#{n}(?!\d)", out))
