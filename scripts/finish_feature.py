#!/usr/bin/env python3
"""Merge a tested feature branch into develop.

Call this after tests pass. It:
  1. Fetches latest from origin
  2. Checks out the feature/<N>-* branch
  3. Merges it into the target branch with --no-ff
  4. Pushes the target branch
  5. Deletes the feature branch locally and on origin

On success, writes to stdout:
    FINISH_FEATURE_OUTCOME merged sha=<sha> branch=<branch>

On merge conflict: aborts cleanly, posts a comment, exits non-zero.
Label transitions are managed exclusively by sprint_manager via state_machine.transition().

Usage:
    python3 ~/commander/scripts/finish_feature.py --issue 42

Run from the git root of the repository (NOT from dashboard/).
"""
import argparse
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).parent.parent
_DASHBOARD_DIR = _REPO_ROOT / "apps" / "dashboard"
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(_DASHBOARD_DIR))
from dotenv import load_dotenv  # noqa: E402  (deferred: sys.path set above)
load_dotenv(_DASHBOARD_DIR / ".env")
import github_client  # noqa: E402  (deferred: sys.path set above)
from services.run_id import mint_run_id  # noqa: E402
from services.logging import log as structured_log  # noqa: E402
# Bound once, here, as a module object rather than re-resolved through
# sys.modules on every call: tests patch attributes on the module they hold,
# and a deferred `from ... import name` inside main() silently picks up a
# *different* module object once anything purges services.* from sys.modules
# (issue #2337).
from services.sprint_manager import sprint_branch  # noqa: E402


def _run(*cmd) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


def _is_true_merge_commit(sha: str, run=None) -> bool:
    """Return True when `sha` is a true merge commit (issue #1441).

    A true merge commit records two (or more) `parent` lines in its object;
    a fast-forward or squash commit records exactly one. Detected via
    `git cat-file -p <sha>`.
    """
    run = run or _try
    ok, out = run("git", "cat-file", "-p", sha)
    if not ok:
        return False
    parent_lines = [ln for ln in out.splitlines() if ln.startswith("parent ")]
    return len(parent_lines) >= 2


def _changed_files_for_merge(merge_sha: str, target: str, run=None) -> list[str]:
    """Files a merged ticket changed, robust to ff/squash merges (issue #1441).

    True merge commit (two parents): diff the merge against its first parent —
    this captures the whole feature branch and is the original behavior (AC2).

    ff/squash commit (single parent): `--first-parent` would diff only the tip
    commit against its lone parent, undercounting the branch. Fall back to
    diffing `merge_sha` against its merge-base with `target` so every commit on
    the feature branch is covered (AC3/AC4).
    """
    run = run or _try
    if _is_true_merge_commit(merge_sha, run=run):
        ok, out = run(
            "git", "diff-tree", "-r", "--no-commit-id", "--name-only",
            "--first-parent", merge_sha,
        )
    else:
        sys.stdout.write(
            f"merge_sha {merge_sha[:8]} is single-parent — using merge-base diff\n"
        )
        ok_mb, merge_base = run("git", "merge-base", target, merge_sha)
        if ok_mb and merge_base:
            ok, out = run("git", "diff", "--name-only", f"{merge_base}..{merge_sha}")
        else:
            # No common ancestor with target — diff against the single parent.
            ok, out = run("git", "diff", "--name-only", f"{merge_sha}^..{merge_sha}")
    return [f for f in out.splitlines() if f.strip()] if ok else []


def _record_merge_accuracy(
    issue_num: int, merge_sha: str, repo_root: Path, target: str = "develop"
) -> None:
    """Record estimator file-prediction accuracy for a merged ticket (issue #1417).

    Compares the estimate's files_likely_affected against the files actually
    changed by the merge commit. Best-effort: failures are logged and ignored.
    """
    try:
        from services.sprint_manager.estimate_accuracy import (
            find_commander_dir,
            record_accuracy,
        )

        commander_dir = find_commander_dir(start=repo_root)
        if not commander_dir:
            return

        estimates_json = commander_dir / "estimates" / f"issue-{issue_num}.json"
        if not estimates_json.exists():
            return

        import json
        est = json.loads(estimates_json.read_text(encoding="utf-8"))
        predicted = est.get("files_likely_affected") or []

        # Get files actually changed by the merge. Robust to ff/squash merges:
        # a single-parent merge_sha falls back to a merge-base diff (issue #1441).
        actual = _changed_files_for_merge(merge_sha, target)

        accuracy_dir = commander_dir / "estimates" / "accuracy"
        record_accuracy(issue_num, predicted, actual, accuracy_dir)
        sys.stdout.write(f"Accuracy recorded for issue #{issue_num} → {accuracy_dir / f'issue-{issue_num}.json'}\n")
    except Exception as exc:
        sys.stdout.write(f"Warning: could not record accuracy for #{issue_num}: {exc}\n")


def _try(*cmd) -> tuple[bool, str]:
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode == 0, r.stdout.strip()


def _changed_files_vs_target(branch: str, target: str) -> list[str]:
    """Files the feature branch changes relative to its merge-base with target."""
    ok, out = _try("git", "diff", "--name-only", f"{target}...origin/{branch}")
    if not ok:
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def _run_suite_on_branch(
    branch: str,
    timeout_seconds: int,
    pytest_args_str: str | None = None,
    explicit_args: list[str] | None = None,
) -> tuple[str, bool]:
    """Run pytest against origin/<branch> in a throwaway worktree.

    A worktree is used rather than a checkout because finish_feature deliberately
    never checks the feature branch out — it may be checked out in the coder
    worktree, where git would refuse.

    Returns (combined_output, timed_out).

    Uses a process-group kill on timeout (issue #2345) so nested pytest
    grandchildren spawned by meta-tests cannot survive as PPID-1 orphans.
    """
    import tempfile

    from services.sprint_manager.pytest_runner import run_pytest

    # Default excludes live_http tests so baseline counts are stable across runs (#2339).
    # Use shlex.split so quoted expressions like -m "not live_http" parse correctly.
    # `explicit_args` (flake re-run, #2405) bypasses all scope resolution.
    pytest_args = explicit_args or shlex.split(
        os.environ.get("COMMANDER_BASELINE_PYTEST_ARGS")
        or pytest_args_str
        or 'tests/ -q -m "not live_http"'
    )
    tmpdir = tempfile.mkdtemp(prefix="commander-baseline-")
    wt = str(Path(tmpdir) / "wt")
    try:
        ok, out = _try("git", "worktree", "add", "--detach", wt, f"origin/{branch}")
        if not ok:
            return (f"could not create worktree for origin/{branch}: {out}", False)
        try:
            proc = run_pytest(
                pytest_args, cwd=wt, timeout=timeout_seconds,
            )
            return ((proc.stdout or "") + (proc.stderr or ""), False)
        except subprocess.TimeoutExpired as exc:
            partial = (exc.stdout or b"")
            if isinstance(partial, bytes):
                partial = partial.decode("utf-8", "replace")
            return (partial, True)
    finally:
        _try("git", "worktree", "remove", "--force", wt)
        shutil.rmtree(tmpdir, ignore_errors=True)


def _run_scoped_tests_on_branch(
    branch: str, changed: list[str], timeout_seconds: int,
):
    """Run only the ticket's AC tests + affected tests on origin/<branch> (#2707).

    Returns (output, timed_out, selection, seconds). Selection is computed inside
    the worktree so tests the branch adds are visible; the code graph is read from
    this clone. No test is selected -> pytest is not run at all.
    """
    import tempfile
    import time

    from services.sprint_manager.affected_tests import select_tests
    from services.sprint_manager.pytest_runner import run_pytest

    tmpdir = tempfile.mkdtemp(prefix="commander-scoped-")
    wt = str(Path(tmpdir) / "wt")
    t0 = time.monotonic()
    try:
        ok, out = _try("git", "worktree", "add", "--detach", wt, f"origin/{branch}")
        if not ok:
            return (f"could not create worktree for origin/{branch}: {out}", False, None, 0.0)
        sel = select_tests(
            changed, Path(wt), graph_db=_REPO_ROOT / ".code-review-graph" / "graph.db",
        )
        for line in sel.log_lines():
            sys.stdout.write(line + "\n")
        if not sel.selected:
            return ("", False, sel, time.monotonic() - t0)
        args = ["-q", "-m", "not live_http", *sel.selected]
        try:
            proc = run_pytest(args, cwd=wt, timeout=timeout_seconds)
            return ((proc.stdout or "") + (proc.stderr or ""), False, sel, time.monotonic() - t0)
        except subprocess.TimeoutExpired as exc:
            partial = exc.stdout or b""
            if isinstance(partial, bytes):
                partial = partial.decode("utf-8", "replace")
            return (partial, True, sel, time.monotonic() - t0)
    finally:
        _try("git", "worktree", "remove", "--force", wt)
        shutil.rmtree(tmpdir, ignore_errors=True)


def _scoped_check_or_exit(
    issue_num: int, branch: str, changed: list[str], baseline, timeout_seconds: int,
    repo, override: bool,
) -> None:
    """Per-ticket gate: selected tests must not fail unless the baseline already fails them."""
    from services.sprint_manager.affected_tests import selection_path, write_selection
    from services.sprint_manager.merge_baseline import (
        parse_errored_test_ids,
        parse_failed_test_ids,
    )

    sys.stdout.write(
        f"Running affected tests on origin/{branch} (full suite runs once at sprint wrap-up)…\n"
    )
    output, timed_out, sel, secs = _run_scoped_tests_on_branch(branch, changed, timeout_seconds)
    if sel is not None:
        try:
            write_selection(selection_path(_REPO_ROOT, issue_num), issue_num, sel, round(secs, 1))
        except OSError:
            pass
    sys.stdout.write(f"Tester selection ran in {secs:.1f}s\n")
    if sel is None:
        sys.stderr.write(output + "\n")
        sys.exit(1)

    known = set((baseline.failed_test_ids if baseline else []) or []) | set(
        (baseline.errored_test_ids if baseline and baseline.errored_test_ids else []) or []
    )
    bad = sorted(
        (set(parse_failed_test_ids(output)) | set(parse_errored_test_ids(output))) - known
    )
    if timed_out:
        bad_msg = f"the selected tests exceeded {timeout_seconds}s"
    elif bad:
        bad_msg = "selected tests failing that are not in the baseline:\n" + "".join(
            f"  - {t}\n" for t in bad
        )
    else:
        sys.stdout.write("Affected-test check passed.\n")
        return
    body = f"⛔ **Merge refused by the affected-test check**\n\n```\n{bad_msg}\n```"
    sys.stderr.write(bad_msg + "\n")
    _post_comment(issue_num, body, repo)
    if not override:
        sys.exit(1)
    _record_override(issue_num, "affected tests failed", repo)


def _baseline_check_or_exit(issue_num: int, branch: str, target: str, repo, override: bool) -> None:
    """Refuse the merge when the branch adds failures beyond the recorded baseline.

    The orchestrator's gate pipeline was deleted in the 2026-08 shrink; this is
    the one objective check standing between "tester says pass" and develop.
    """
    from services.sprint_manager.merge_baseline import (
        check_against_baseline,
        load_baseline,
        parse_errored_test_ids,
        parse_failed_test_ids,
    )
    from services.sprint_manager.suite_health_gate import _parse_pytest_output

    # Kill switch. The check refuses when no baseline is recorded, which is the
    # right default for an unmeasured project but would block every merge on a
    # project that has not run record_test_baseline.py yet. Set
    # COMMANDER_BASELINE_CHECK=0 to disable during rollout.
    if os.environ.get("COMMANDER_BASELINE_CHECK", "1").strip() in ("0", "false", "no"):
        sys.stdout.write(
            "Baseline-delta check disabled (COMMANDER_BASELINE_CHECK=0) — merging unchecked.\n"
        )
        return

    project = repo or github_client.repo()
    commander_dir = _REPO_ROOT / ".commander"
    # 600s was below commander's own measured suite time (741.96s on develop,
    # 2026-08-20), so the check timed out and refused every merge — a refusal on
    # timeout is indistinguishable from a real regression to whoever reads it.
    # 1800s leaves headroom on a suite of this size without waiting forever on a
    # genuinely hung run; override per-project with COMMANDER_BASELINE_TIMEOUT.
    timeout_seconds = int(os.environ.get("COMMANDER_BASELINE_TIMEOUT", "1800"))

    changed = _changed_files_vs_target(branch, target)
    baseline = load_baseline(project, commander_dir)

    # Docs-only diffs short-circuit before paying for a suite run.
    from services.sprint_manager.merge_baseline import is_docs_only
    if changed and is_docs_only(changed):
        sys.stdout.write("Baseline-delta check skipped: diff touches documentation only.\n")
        return

    # Per-ticket scope (#2707): set by main(); direct callers keep the full run.
    if os.environ.get("COMMANDER_TICKET_SCOPED") == "1":
        _scoped_check_or_exit(
            issue_num, branch, changed, baseline, timeout_seconds, repo, override,
        )
        return

    # The two sides of the comparison must measure the same thing. A baseline
    # recorded over `tests/ -q` cannot be compared against a scoped branch run
    # (issue #2331); warn loudly rather than compare incomparable numbers.
    # Default excludes live_http tests so baseline and per-merge run are comparable (#2339).
    # Default to the args the baseline was recorded with so the two sides always
    # measure the same scope (otherwise the warning below fires on every merge).
    branch_args = (
        os.environ.get("COMMANDER_BASELINE_PYTEST_ARGS")
        or (baseline.pytest_args if baseline is not None and baseline.pytest_args else "")
        or 'tests/ -q -m "not live_http"'
    )
    if baseline is not None and baseline.pytest_args and baseline.pytest_args != branch_args:
        sys.stderr.write(
            f"WARNING: baseline was recorded with pytest args {baseline.pytest_args!r} "
            f"but this run uses {branch_args!r}. The counts are not comparable — "
            f"re-record the baseline with the same scope.\n"
        )

    # Staleness (#2405): a baseline far behind the target mixes unrelated drift
    # into the comparison. Warn by default; COMMANDER_BASELINE_STALE_MODE=refuse
    # turns it into a refusal.
    if baseline is not None:
        from services.sprint_manager.merge_baseline import baseline_staleness, staleness_mode

        stale = baseline_staleness(baseline, target)
        if stale.stale:
            if staleness_mode() == "refuse":
                msg = (
                    f"⛔ **Baseline-delta check refused: stale baseline** — {stale.message}.\n\n"
                    "Re-record with `scripts/record_test_baseline.py --worktree`, or pass "
                    "`--override-baseline`."
                )
                sys.stderr.write(msg + "\n")
                _post_comment(issue_num, msg, repo)
                if not override:
                    sys.exit(1)
                _record_override(issue_num, "stale baseline", repo)
            else:
                sys.stderr.write(f"WARNING: stale baseline — {stale.message}.\n")

    # No baseline means check_against_baseline refuses whatever the suite
    # reports, so refuse now instead of spending up to the timeout first (#2415).
    if baseline is None:
        msg = (
            "⛔ **Baseline-delta check refused: no baseline recorded** for this project. "
            "Record one with `scripts/record_test_baseline.py --repo owner/repo` "
            "(or pass `--override-baseline`). The suite was not run."
        )
        sys.stderr.write(msg + "\n")
        _post_comment(issue_num, msg, repo)
        if not override:
            sys.exit(1)
        _record_override(issue_num, "no baseline recorded", repo)
        return

    sys.stdout.write(f"Running suite on origin/{branch} for baseline-delta check…\n")
    output, timed_out = _run_suite_on_branch(branch, timeout_seconds, branch_args)

    if timed_out:
        msg = (
            f"⛔ **Baseline-delta check could not complete** — the suite on `{branch}` "
            f"exceeded {timeout_seconds}s.\n\n"
            "The merge is refused because the branch is unverified, not because it failed. "
            "Scope the run with `COMMANDER_BASELINE_PYTEST_ARGS`, raise "
            "`COMMANDER_BASELINE_TIMEOUT`, or re-run with `--override-baseline` "
            "if you have verified it another way."
        )
        sys.stderr.write(msg + "\n")
        _post_comment(issue_num, msg, repo)
        if not override:
            sys.exit(1)
        _record_override(issue_num, "suite run timed out", repo)
        return

    from services.sprint_manager.merge_baseline import collection_failed

    counts = _parse_pytest_output(output)
    passed, failed, errored = counts.passed, counts.failed, counts.errors
    # A run that aborted at collection reports zero failures for a suite that
    # never executed. Passing that straight into the delta check compares 0 to 0
    # and waves the merge through, which is what #2331 found. Report both the
    # collection state and the pass count so the check can refuse.
    check = check_against_baseline(
        failed_now=failed,
        failing_test_ids_now=parse_failed_test_ids(output),
        baseline=baseline,
        changed_files=changed or None,
        passed_now=passed,
        collection_error=collection_failed(output),
        errored_now=errored,
        erroring_test_ids_now=parse_errored_test_ids(output),
    )

    if not check.allowed and check.new_failing_tests and passed + failed > 0:
        # Flake retry (#2405): re-run only the newly failing IDs once; an ID that
        # passes on retry is a flake and does not count. Only IDs that fail again do.
        from services.sprint_manager.merge_baseline import (
            MAX_RETRY_IDS,
            flaky_ids_after_rerun,
            new_failure_candidates,
        )

        candidates = new_failure_candidates(parse_failed_test_ids(output), baseline)
        if 0 < len(candidates) <= MAX_RETRY_IDS:
            sys.stdout.write(
                f"Re-running {len(candidates)} newly failing test(s) once to rule out flakes…\n"
            )
            rerun_out, rerun_timed_out = _run_suite_on_branch(
                branch, timeout_seconds, None, ["-q", "-p", "no:cacheprovider", *candidates],
            )
            flaky = [] if rerun_timed_out else flaky_ids_after_rerun(candidates, rerun_out)
            if flaky:
                sys.stdout.write(
                    f"{len(flaky)} test(s) passed on retry and are treated as flaky:\n"
                    + "".join(f"  - {t}\n" for t in flaky)
                )
                flaky_set = set(flaky)
                check = check_against_baseline(
                    failed_now=max(failed - len(flaky), 0),
                    failing_test_ids_now=[i for i in parse_failed_test_ids(output) if i not in flaky_set],
                    baseline=baseline,
                    changed_files=changed or None,
                    passed_now=passed + len(flaky),
                    collection_error=collection_failed(output),
                )

    if check.allowed:
        sys.stdout.write(check.summary() + "\n")
        return

    body = f"⛔ **Merge refused by the baseline-delta check**\n\n```\n{check.summary()}\n```"
    sys.stderr.write(check.summary() + "\n")
    _post_comment(issue_num, body, repo)

    if not override:
        sys.exit(1)
    _record_override(issue_num, check.reason, repo)


def _post_comment(issue_num: int, body: str, repo) -> None:
    try:
        github_client.add_comment(issue_num, body, repo_name=repo)
    except Exception:
        pass


def _record_override(issue_num: int, reason: str, repo) -> None:
    """An override is a decision, so it is written down where the ticket lives."""
    msg = (
        "⚠️ **Baseline-delta check overridden by the operator.**\n\n"
        f"The check refused this merge: {reason}\n\n"
        "`--override-baseline` was passed, so the merge proceeded anyway."
    )
    sys.stdout.write("Baseline-delta check OVERRIDDEN — proceeding with merge.\n")
    _post_comment(issue_num, msg, repo)


def find_branch(issue_num: int) -> str | None:
    """Find feature/<N>-* locally first, then on remote."""
    ok, out = _try("git", "branch", "--list", f"feature/{issue_num}-*")
    if ok and out.strip():
        return out.strip().splitlines()[0].strip().lstrip("*+ ")

    ok, out = _try("git", "branch", "-r", "--list", f"origin/feature/{issue_num}-*")
    if ok and out.strip():
        return out.strip().splitlines()[0].strip().removeprefix("origin/")

    return None


def main():
    _run_id = mint_run_id("manual")
    os.environ["COMMANDER_RUN_ID"] = _run_id
    structured_log.set_context(run_id=_run_id, source="finish_feature")

    p = argparse.ArgumentParser(description="Merge feature branch into target branch after tests pass")
    p.add_argument("--issue", type=int, required=True, help="Issue number")
    p.add_argument("--repo",  default=None,            help="owner/repo override")
    p.add_argument(
        "--target-branch",
        default=os.environ.get("COMMANDER_MERGE_TARGET", "develop"),
        help="Branch to merge into (default: COMMANDER_MERGE_TARGET env var or 'develop')",
    )
    p.add_argument(
        "--override-baseline",
        action="store_true",
        help="Merge even if the baseline-delta check refuses. The override is recorded on the issue.",
    )
    args = p.parse_args()
    target = args.target_branch

    # When no explicit target was given (neither --target-branch nor
    # COMMANDER_MERGE_TARGET), auto-detect the sprint branch for this issue
    # so the tester merges into sprint/sprint-N rather than develop (#2329).
    # Falls back to develop when no sprint branch exists, preserving the
    # existing behaviour for projects that don't use sprint branches.
    _explicit_target = (
        args.target_branch != "develop"
        or os.environ.get("COMMANDER_MERGE_TARGET", "").strip()
    )
    if not _explicit_target:
        try:
            detected = sprint_branch.detect_sprint_branch_for_issue(
                args.issue, repo_name=args.repo, strict=True,
            )
        except sprint_branch.SprintBranchLookupError as exc:
            # Fail closed: falling back to develop would merge a sprint ticket
            # straight into develop on a transient GitHub error.
            sys.stderr.write(
                f"ERROR: cannot determine sprint branch for issue #{args.issue}: {exc}\n"
                "Refusing to fall back to develop. Retry, or pass --target-branch.\n"
            )
            sys.exit(2)
        if detected:
            target = detected

    structured_log.set_context(issue_num=args.issue)
    structured_log.info("feature_finish_start", f"merging feature branch for issue #{args.issue} into {target}", issue_num=args.issue)

    # Fetch so remote-only branches are visible
    sys.stdout.write(str("Fetching from origin…") + "\n")
    _run("git", "fetch", "origin")

    branch = find_branch(args.issue)
    if not branch:
        sys.stderr.write(str(f"Error: no branch found matching feature/{args.issue}-*\n"
            "Are you in the git root? Has start_feature.py been run?") + "\n")
        sys.exit(1)

    # Do NOT check out the feature branch locally — it may be checked out in
    # another worktree (e.g. the coder worktree), which causes git to refuse.
    # origin/<branch> is already current after the fetch above.

    # Gate the merge on the baseline-delta check (issue #2316). Runs on the
    # feature branch, before any merge commit exists, and exits non-zero on
    # refusal so nothing reaches the target branch.
    # Per-ticket: only the AC + affected tests (#2707). The full suite and
    # baseline-delta gate run once at sprint wrap-up (dispatch_runner._gate_sprint_pr).
    # COMMANDER_PER_TICKET_FULL_SUITE=1 restores the old per-ticket full run.
    if os.environ.get("COMMANDER_PER_TICKET_FULL_SUITE", "0").strip() not in ("1", "true", "yes"):
        os.environ["COMMANDER_TICKET_SCOPED"] = "1"
    _baseline_check_or_exit(args.issue, branch, target, args.repo, args.override_baseline)

    sys.stdout.write(str(f"Merging {branch} → {target}…") + "\n")

    # Ensure target branch is available locally
    ok, _ = _try("git", "show-ref", "--verify", "--quiet", f"refs/heads/{target}")
    if ok:
        _run("git", "checkout", target)
        _run("git", "pull", "origin", target)
    else:
        _run("git", "checkout", "--track", f"origin/{target}")

    # Clear staged generated binary files (e.g. codedb.snapshot staged by the
    # indexer during test runs) — git refuses to merge if staged files would be
    # overwritten by the merge, even when neither branch tracks the file.
    _try("git", "reset", "HEAD", "--", "codedb.snapshot")

    merge_msg = f"Merge {branch} into {target} (issue #{args.issue})"
    result = subprocess.run(
        ["git", "merge", "--no-ff", f"origin/{branch}", "-m", merge_msg],
        capture_output=True, text=True,
    )

    if result.returncode != 0:
        _try("git", "merge", "--abort")
        conflict_comment = (
            f"❌ **Merge conflict** — could not merge `{branch}` into `{target}` automatically.\n\n"
            f"Resolve manually:\n"
            f"```bash\n"
            f"git checkout {target}\n"
            f"git merge {branch}\n"
            f"# fix conflicts, then:\n"
            f"git add . && git commit\n"
            f"git push origin {target}\n"
            f"git branch -d {branch}\n"
            f"git push origin --delete {branch}\n"
            f"```"
        )
        sys.stderr.write(str(conflict_comment) + "\n")
        try:
            github_client.add_comment(args.issue, conflict_comment, repo_name=args.repo)
        except Exception:
            pass
        sys.exit(1)

    ok, merge_sha = _try("git", "rev-parse", "HEAD")
    if not ok or not merge_sha:
        merge_sha = ""

    # Record estimator accuracy before pushing / deleting the branch (AC1/AC7).
    if merge_sha:
        _record_merge_accuracy(args.issue, merge_sha, _REPO_ROOT, target)

    # A concurrent merge into the same target can reject this push. Pull the new
    # remote tip (merging it into our merge commit) and retry once; if it still
    # fails, undo the unpushed local merge so the next run does not start from a
    # diverged target. ORIG_HEAD-style rollback is limited to the merge commit
    # created above (merge_sha) — nothing else is touched.
    pushed = _try("git", "push", "origin", target)[0]
    if not pushed:
        _try("git", "pull", "--no-rebase", "--no-edit", "origin", target)
        pushed = _try("git", "push", "origin", target)[0]
    if not pushed:
        if merge_sha:
            _try("git", "reset", "--hard", f"{merge_sha}^1")
        msg = (
            f"❌ **Push of `{target}` rejected** after retry — the merge of `{branch}` was "
            f"rolled back locally and nothing was pushed. Re-run the tester step."
        )
        sys.stderr.write(msg + "\n")
        try:
            github_client.add_comment(args.issue, msg, repo_name=args.repo)
        except Exception:
            pass
        sys.exit(1)
    sys.stdout.write(str(f"Pushed {target}.") + "\n")

    # Clean up feature branch — use -D (force) since the branch may be checked
    # out in the coder worktree, where -d would be rejected by git.
    _try("git", "branch", "-D", branch)
    _try("git", "push", "origin", "--delete", branch)

    sys.stdout.write(str(f"✅  Merged {branch} into {target}") + "\n")
    sys.stdout.write(str("    Feature branch deleted locally and on origin") + "\n")
    # Signal to dispatch_runner that the merge succeeded.
    sys.stdout.write(str(f"FINISH_FEATURE_OUTCOME merged sha={merge_sha} branch={branch}") + "\n")

    # finish_feature is the single owner of the SIT -> UAT transition, for both a
    # manual /tester run and API dispatch (dispatch_runner only verifies it).
    # The merge already landed, so a failed transition exits non-zero only after
    # the merged marker: callers can tell "merged but stuck on SIT" from success.
    if _apply_uat(args.issue, args.repo) is False:
        sys.exit(1)


def _apply_uat(issue_num: int, repo) -> bool:
    """Transition the ticket to UAT after a successful merge.

    This is the only place the UAT label is applied: the tester prompt tells the
    agent not to touch labels, and dispatch_runner only verifies the result
    (ticket_verify.ticket_advanced). The old env-var skip keyed on
    COMMANDER_SPRINT_RUNNING, which nothing sets since the orchestrator was
    deleted (issue #2411). transition() is a no-op if already in UAT.
    """
    try:
        from services.sprint_manager.state_machine import TicketState, transition
        transition(issue_num, TicketState.UAT, actor="finish_feature", repo=repo)
        sys.stdout.write(str(f"Label transitioned to UAT for issue #{issue_num}\n"))
        return True
    except Exception as exc:
        sys.stdout.write(str(f"Warning: UAT transition failed for #{issue_num}: {exc}\n"))
        sys.stdout.write(f"FINISH_FEATURE_OUTCOME uat_transition_failed issue={issue_num}\n")
        return False


if __name__ == "__main__":
    main()
