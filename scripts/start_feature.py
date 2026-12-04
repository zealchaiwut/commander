#!/usr/bin/env python3
"""Create a feature branch for an issue and prepare it for development.

Usage:
    python3 ~/commander/scripts/start_feature.py --issue 42

Run from the git root of the repository being worked on (NOT from dashboard/).
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).parent.parent
_DASHBOARD_DIR = _REPO_ROOT / "apps" / "dashboard"
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(_DASHBOARD_DIR))
from dotenv import load_dotenv
load_dotenv(_DASHBOARD_DIR / ".env")
import github_client
from services.run_id import mint_run_id
from services.logging import log as structured_log
# Bound once, here, as a module object rather than re-resolved through
# sys.modules on every call: tests patch attributes on the module they hold,
# and a deferred `from ... import name` inside main() silently picks up a
# *different* module object once anything purges services.* from sys.modules
# (issue #2337).
from services.sprint_manager import sprint_branch


def _run(*cmd) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


def _try(*cmd) -> tuple[bool, str]:
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode == 0, r.stdout.strip()


def slugify(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")[:40]


def ensure_develop(repo_name: str | None) -> None:
    """Create develop off main if it doesn't exist locally or remotely."""
    ok, _ = _try("git", "show-ref", "--verify", "--quiet", "refs/heads/develop")
    if ok:
        return

    ok, _ = _try("git", "ls-remote", "--exit-code", "origin", "refs/heads/develop")
    if ok:
        sys.stdout.write(str("Fetching develop from origin…") + "\n")
        _run("git", "fetch", "origin")
        _run("git", "checkout", "--track", "origin/develop")
        return

    sys.stdout.write(str("develop branch not found — creating off main…") + "\n")
    _run("git", "checkout", "main")
    _run("git", "pull", "origin", "main")
    _run("git", "checkout", "-b", "develop")
    _run("git", "push", "-u", "origin", "develop")
    sys.stdout.write(str("Created and pushed develop branch.") + "\n")


def main():
    _run_id = mint_run_id("manual")
    os.environ["COMMANDER_RUN_ID"] = _run_id
    structured_log.set_context(run_id=_run_id, source="start_feature")

    p = argparse.ArgumentParser(description="Create a feature branch for a GitHub issue")
    p.add_argument("--issue", type=int, required=True, help="Issue number")
    p.add_argument("--repo",  default=None,            help="owner/repo override")
    p.add_argument(
        "--base-branch",
        default="develop",
        help="Branch to base the feature branch off (default: develop)",
    )
    args = p.parse_args()
    structured_log.set_context(issue_num=args.issue)
    structured_log.info("feature_start", f"starting feature branch for issue #{args.issue}", issue_num=args.issue)

    issue = github_client.get_issue(args.issue, repo_name=args.repo)
    title  = issue.get("title", f"issue-{args.issue}")
    slug   = slugify(title)
    branch = f"feature/{args.issue}-{slug}"
    short  = args.issue
    base   = args.base_branch

    # When the caller did not override --base-branch, auto-detect the sprint
    # branch for this issue.  Falls back to develop when no sprint branch
    # exists so projects without the sprint-branch model keep working (#2329).
    if base == "develop":
        try:
            detected = sprint_branch.detect_sprint_branch_for_issue(
                args.issue, repo_name=args.repo, strict=True,
            )
        except sprint_branch.SprintBranchLookupError as exc:
            sys.stderr.write(
                f"ERROR: cannot determine sprint branch for issue #{args.issue}: {exc}\n"
                "Refusing to branch from develop. Retry, or pass --base-branch.\n"
            )
            sys.exit(2)
        if detected:
            base = detected

    sys.stdout.write(str(f"Issue #{short}: {title}") + "\n")
    sys.stdout.write(str(f"Branch:         {branch}") + "\n")
    sys.stdout.write(str(f"Base:           {base}") + "\n")

    ensure_develop(args.repo)

    # Already exists locally → just check out
    ok, _ = _try("git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}")
    if ok:
        sys.stdout.write(str(f"Branch {branch} already exists locally — checking out.") + "\n")
        _run("git", "checkout", branch)
        sys.stdout.write(str(f"✅  Checked out {branch}") + "\n")
        return

    # Already exists on remote → track it
    ok, _ = _try("git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}")
    if ok:
        sys.stdout.write(str(f"Branch {branch} exists on remote — checking out.") + "\n")
        _run("git", "fetch", "origin")
        _run("git", "checkout", "--track", f"origin/{branch}")
        sys.stdout.write(str(f"✅  Checked out {branch}") + "\n")
        return

    # Fresh branch off base branch
    _run("git", "fetch", "origin")
    ok, _ = _try("git", "show-ref", "--verify", "--quiet", f"refs/heads/{base}")
    if ok:
        _run("git", "checkout", base)
        _try("git", "pull", "origin", base)
    else:
        # base branch only on remote (e.g. sprint branch)
        _run("git", "checkout", "--track", f"origin/{base}")
    _run("git", "checkout", "-b", branch)
    _run("git", "push", "-u", "origin", branch)

    github_client.add_comment(
        short,
        f"🌿 Started work on branch `{branch}` (based off `{base}`)",
        repo_name=args.repo,
    )

    sys.stdout.write(str(f"✅  Created and pushed {branch} (based off {base})") + "\n")
    sys.stdout.write(str(branch) + "\n")   # last line: branch name for scripts that capture output


if __name__ == "__main__":
    main()
